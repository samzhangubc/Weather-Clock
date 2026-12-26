"""Display a full-colour frame on the active internal Linux DRM connector."""
import ctypes as c
import fcntl
import mmap
import os
from pathlib import Path
import struct

drm = c.CDLL('libdrm.so.2', use_errno=True)
uint = c.c_uint32


class Connector(c.Structure):
    _fields_ = [(field, uint) for field in ('id', 'encoder', 'kind', 'number', 'connected')]


class Encoder(c.Structure):
    _fields_ = [('id', uint), ('kind', uint), ('crtc', uint)]


class Mode(c.Structure):
    _fields_ = [('clock', uint), ('width', c.c_uint16), ('hparams', c.c_uint16*4),
                ('height', c.c_uint16), ('vparams', c.c_uint16*4), ('refresh', uint),
                ('flags', uint), ('kind', uint), ('name', c.c_char*32)]


class Crtc(c.Structure):
    _fields_ = [('id', uint), ('buffer', uint), ('x', uint), ('y', uint),
                ('width', uint), ('height', uint), ('valid', c.c_int), ('mode', Mode),
                ('gamma', c.c_int)]


def query(fd, name, identifier, structure):
    get = getattr(drm, 'drmModeGet'+name)
    get.restype = c.POINTER(structure)
    pointer = get(fd, identifier)
    if not pointer:
        raise OSError(c.get_errno(), name)
    result = structure.from_buffer_copy(pointer.contents)
    getattr(drm, 'drmModeFree'+name)(pointer)
    return result


def check(result, operation):
    if result:
        raise OSError(c.get_errno(), operation)


class Panel:
    def __init__(self):
        port = next(p for p in Path('/sys/class/drm').glob('card*-eDP-*')
                    if (p/'enabled').read_text().strip() == 'enabled')
        self.device = open('/dev/dri/'+port.name.split('-')[0], 'r+b', buffering=0)
        self.fd = self.device.fileno()
        self.connector = uint(int((port/'connector_id').read_text()))
        connector = query(self.fd, 'Connector', self.connector, Connector)
        encoder = query(self.fd, 'Encoder', connector.encoder, Encoder)
        self.original = query(self.fd, 'Crtc', encoder.crtc, Crtc)
        if not self.original.valid or not drm.drmIsMaster(self.fd):
            raise RuntimeError('Built-in display is busy or inactive')
        self.size = self.original.width, self.original.height
        self.frames = []
        self.active = False

    def allocate(self):
        width, height = self.size
        # DRM_IOCTL_MODE_CREATE_DUMB and DRM_IOCTL_MODE_MAP_DUMB
        request = bytearray(struct.pack('=6IQ', height, width, 32, 0, 0, 0, 0))
        fcntl.ioctl(self.fd, 0xc02064b2, request)
        _, _, _, _, handle, self.pitch, size = struct.unpack('=6IQ', request)
        fb = uint()
        check(drm.drmModeAddFB(self.fd, width, height, 24, 32, self.pitch, handle,
                               c.byref(fb)), 'Register framebuffer')
        offset = bytearray(struct.pack('=IIQ', handle, 0, 0))
        fcntl.ioctl(self.fd, 0xc01064b3, offset)
        address = struct.unpack_from('=Q', offset, 8)[0]
        self.frames.append((fb.value, mmap.mmap(self.fd, size, offset=address)))

    def select(self, frame):
        old = self.original
        check(drm.drmModeSetCrtc(self.fd, old.id, frame, old.x, old.y,
                                 c.byref(self.connector), 1, c.byref(old.mode)), 'Select frame')

    def show(self, image, patch, position):
        # Write only to the back buffer. A page flip tells the panel to refresh
        # even when the graphics driver has put a static screen into self-refresh.
        if not self.frames:
            self.allocate()
            self.allocate()
        if image is not None:
            self.base = image.tobytes('raw', 'BGRX', self.pitch)
            self.pending = 2
        self.frame, target = self.frames[0]
        if self.pending:
            target[:len(self.base)] = self.base
            self.pending -= 1
        x, y = position
        stride = patch.width * 4
        data = patch.tobytes('raw', 'BGRX')
        for start in range(0, len(data), stride):
            offset = (y + start // stride) * self.pitch + x * 4
            target[offset:offset + stride] = data[start:start + stride]
        if not self.active or drm.drmModePageFlip(self.fd, self.original.id, self.frame, 0, None):
            self.select(self.frame)
            self.active = True
        self.frames.reverse()

    def close(self):
        try:
            if self.active and drm.drmIsMaster(self.fd):
                self.select(self.original.buffer)
        finally:
            for _, buffer in self.frames:
                buffer.close()
            self.device.close()


if __name__ == '__main__':
    panel = Panel()
    print(panel.size, panel.original.mode.name, panel.original.buffer, panel.original.id)
    panel.allocate()
    print(panel.pitch)
    panel.close()

"""
Tests for the kivy.graphics.opengl wrappers.

A GL call that fails writes nothing into its output buffer. The wrappers
must then return zeros or empty values, not whatever the heap held. Each
test first makes a call that succeeds with a buffer of the same size, so a
buffer left uninitialized would pick up that call's data.
"""

import struct
import unittest

from kivy.tests.common import GraphicUnitTest

# No program or shader has this name, so calls on it fail with
# GL_INVALID_VALUE.
INVALID_NAME = 0x7FFF0000

VERTEX_SOURCE = b"""
attribute vec4 a_long_attribute_name_left_on_the_heap;
uniform vec4 u_long_uniform_name_left_on_the_heap;
void main() {
    gl_Position = a_long_attribute_name_left_on_the_heap
        + u_long_uniform_name_left_on_the_heap;
}
"""

# Desktop GLSL without a #version line rejects a bare precision statement.
FRAGMENT_SOURCE = b"""
#ifdef GL_ES
precision mediump float;
#endif
void main() {
    gl_FragColor = vec4(1.0);
}
"""

BROKEN_SOURCE = b"""
void main() {
    this is not glsl;
}
"""


def drain_gl_errors():
    from kivy.graphics.opengl import glGetError, GL_NO_ERROR

    while glGetError() != GL_NO_ERROR:
        pass


class GlFailedCallTest(GraphicUnitTest):

    def assert_gl_failed(self):
        from kivy.graphics.opengl import glGetError, GL_NO_ERROR

        self.assertNotEqual(glGetError(), GL_NO_ERROR)

    def make_shader(self, shader_type, source):
        from kivy.graphics.opengl import (
            glCreateShader, glShaderSource, glCompileShader, glDeleteShader)

        shader = glCreateShader(shader_type)
        self.addCleanup(glDeleteShader, shader)
        glShaderSource(shader, source)
        glCompileShader(shader)
        return shader

    def make_program(self):
        from kivy.graphics.opengl import (
            glCreateProgram, glAttachShader, glLinkProgram, glDeleteProgram,
            glGetProgramiv, glGetShaderInfoLog, glGetProgramInfoLog,
            GL_VERTEX_SHADER, GL_FRAGMENT_SHADER, GL_LINK_STATUS)

        program = glCreateProgram()
        self.addCleanup(glDeleteProgram, program)
        shaders = [
            self.make_shader(GL_VERTEX_SHADER, VERTEX_SOURCE),
            self.make_shader(GL_FRAGMENT_SHADER, FRAGMENT_SOURCE),
        ]
        for shader in shaders:
            glAttachShader(program, shader)
        glLinkProgram(program)
        if not glGetProgramiv(program, GL_LINK_STATUS):
            logs = [glGetShaderInfoLog(shader, 2048) for shader in shaders]
            logs.append(glGetProgramInfoLog(program, 2048))
            self.fail(f'shader program did not link: {logs}')
        return program

    def test_glreadpixels(self):
        from kivy.graphics import Fbo
        from kivy.graphics.opengl import (
            glReadPixels, glGenFramebuffers, glBindFramebuffer,
            glDeleteFramebuffers, glGetIntegerv, GL_FRAMEBUFFER,
            GL_FRAMEBUFFER_BINDING, GL_RGBA, GL_UNSIGNED_BYTE)

        size = 128
        fbo = Fbo(size=(size, size), clear_color=(1, 0, 0, 1))
        fbo.bind()
        fbo.clear_buffer()
        red = glReadPixels(0, 0, size, size, GL_RGBA, GL_UNSIGNED_BYTE)
        fbo.release()
        self.assertEqual(red, b'\xff\x00\x00\xff' * size * size)

        drain_gl_errors()
        # A framebuffer with no attachment is incomplete: reading it fails.
        old_fid = glGetIntegerv(GL_FRAMEBUFFER_BINDING)[0]
        fid = glGenFramebuffers(1)[0]
        glBindFramebuffer(GL_FRAMEBUFFER, fid)
        try:
            data = glReadPixels(0, 0, size, size, GL_RGBA, GL_UNSIGNED_BYTE)
            self.assert_gl_failed()
        finally:
            glBindFramebuffer(GL_FRAMEBUFFER, old_fid)
            glDeleteFramebuffers(1, struct.pack('I', fid))
        self.assertEqual(data, bytes(len(red)))

    def test_glgetshaderinfolog(self):
        from kivy.graphics.opengl import (
            glGetShaderInfoLog, GL_FRAGMENT_SHADER)

        broken = self.make_shader(GL_FRAGMENT_SHADER, BROKEN_SOURCE)
        self.assertTrue(glGetShaderInfoLog(broken, 2048))

        drain_gl_errors()
        log = glGetShaderInfoLog(INVALID_NAME, 2048)
        self.assert_gl_failed()
        self.assertEqual(log, b'')

    def test_glgetprograminfolog(self):
        from kivy.graphics.opengl import (
            glGetShaderInfoLog, glGetProgramInfoLog, GL_FRAGMENT_SHADER)

        # Same buffer size as the program log.
        broken = self.make_shader(GL_FRAGMENT_SHADER, BROKEN_SOURCE)
        self.assertTrue(glGetShaderInfoLog(broken, 2048))

        drain_gl_errors()
        log = glGetProgramInfoLog(INVALID_NAME, 2048)
        self.assert_gl_failed()
        self.assertEqual(log, b'')

    def test_glgetshadersource(self):
        from kivy.graphics.opengl import glGetShaderSource, GL_VERTEX_SHADER

        shader = self.make_shader(GL_VERTEX_SHADER, VERTEX_SOURCE)
        self.assertTrue(glGetShaderSource(shader))

        drain_gl_errors()
        source = glGetShaderSource(INVALID_NAME)
        self.assert_gl_failed()
        self.assertEqual(source, b'')

    def test_glgetactiveattrib(self):
        from kivy.graphics.opengl import glGetActiveAttrib

        program = self.make_program()
        name, size, gl_type = glGetActiveAttrib(program, 0)
        self.assertEqual(name, b'a_long_attribute_name_left_on_the_heap')

        drain_gl_errors()
        result = glGetActiveAttrib(INVALID_NAME, 0)
        self.assert_gl_failed()
        self.assertEqual(result, (b'', 0, 0))

    def test_glgetactiveuniform(self):
        from kivy.graphics.opengl import glGetActiveUniform

        program = self.make_program()
        name, size, gl_type = glGetActiveUniform(program, 0)
        self.assertEqual(name, b'u_long_uniform_name_left_on_the_heap')

        drain_gl_errors()
        result = glGetActiveUniform(INVALID_NAME, 0)
        self.assert_gl_failed()
        self.assertEqual(result, (b'', 0, 0))

    def test_glgetattachedshaders(self):
        from kivy.graphics.opengl import glGetAttachedShaders

        program = self.make_program()
        self.assertEqual(len(glGetAttachedShaders(program, 16)), 2)

        drain_gl_errors()
        shaders = glGetAttachedShaders(INVALID_NAME, 16)
        self.assert_gl_failed()
        self.assertEqual(shaders, [])


class GlObjectParameterTest(GraphicUnitTest):

    def test_glgetbufferparameteriv(self):
        from kivy.graphics.opengl import (
            glGenBuffers, glBindBuffer, glBufferData, glDeleteBuffers,
            glGetBufferParameteriv, glGetIntegerv, GL_ARRAY_BUFFER,
            GL_ARRAY_BUFFER_BINDING, GL_BUFFER_SIZE, GL_BUFFER_USAGE,
            GL_STATIC_DRAW)

        old_buffer = glGetIntegerv(GL_ARRAY_BUFFER_BINDING)[0]
        buffer = glGenBuffers(1)[0]
        glBindBuffer(GL_ARRAY_BUFFER, buffer)
        try:
            glBufferData(GL_ARRAY_BUFFER, 64, bytes(64), GL_STATIC_DRAW)
            size = glGetBufferParameteriv(GL_ARRAY_BUFFER, GL_BUFFER_SIZE)
            usage = glGetBufferParameteriv(GL_ARRAY_BUFFER, GL_BUFFER_USAGE)
        finally:
            glBindBuffer(GL_ARRAY_BUFFER, old_buffer)
            glDeleteBuffers(1, struct.pack('I', buffer))
        self.assertEqual(size, 64)
        self.assertEqual(usage, GL_STATIC_DRAW)

    def test_glgetframebufferattachmentparameteriv(self):
        from kivy.graphics import Fbo
        from kivy.graphics.opengl import (
            glGetFramebufferAttachmentParameteriv, GL_FRAMEBUFFER,
            GL_COLOR_ATTACHMENT0, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE,
            GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME, GL_TEXTURE)

        fbo = Fbo(size=(16, 16))
        fbo.bind()
        try:
            object_type = glGetFramebufferAttachmentParameteriv(
                GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE)
            object_name = glGetFramebufferAttachmentParameteriv(
                GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME)
        finally:
            fbo.release()
        self.assertEqual(object_type, GL_TEXTURE)
        self.assertEqual(object_name, fbo.texture.id)


if __name__ == '__main__':
    unittest.main()

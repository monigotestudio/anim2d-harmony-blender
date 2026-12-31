# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
#
# Audio support: import a sound file, hear it while scrubbing/dragging the playhead and see its
# waveform in the Dope Sheet / Timeline.
#
# Adapted from the audio part of "Pegbar by Coffee Cat" (pegbar/audio.py, pegbar-blender v0.16.0,
# GPL-3.0-or-later, https://github.com/danilars-maker/pegbar-blender): sound_envelope, scene_envelope,
# the Dope Sheet waveform draw handler and the import/remove operators. Changes: settings live on the
# scene instead of the add-on preferences, the thumbnail-strip offset was removed, and the panel is
# part of this add-on's "2D Anim" tab. See NOTICE.md.

import math
import os

import bpy
from bpy.props import BoolProperty, IntProperty

AUDIO_GLOB = "*.wav;*.mp3;*.ogg;*.flac;*.m4a;*.aac;*.aif;*.aiff;*.opus"

_env_cache = {}    # (path, fps, name) -> (peaks, rms) per frame
_wave_handle = None


def _tag_redraw(context):
    for area in context.screen.areas if context.screen else []:
        area.tag_redraw()


def sound_strips(scene):
    se = scene.sequence_editor
    if se is None:
        return []
    return [s for s in se.strips_all if s.type == "SOUND" and s.sound is not None]


_decode_errors = {}   # sound name -> last reason, shown in the panel


def _read_samples(sound, path):
    """(mono float32 samples, sample rate). Tries several ways, because the aud API differs between Blender versions."""
    import numpy as np
    import aud
    errors = []

    def mono(data):
        a = np.abs(np.asarray(data, dtype=np.float32))
        return a.max(axis=1) if a.ndim > 1 else a

    attempts = (
        ("aud.Sound", lambda: aud.Sound(path)),
        ("aud.Sound.file", lambda: aud.Sound.file(path)),
        ("sound.factory", lambda: sound.factory),
    )
    for label, make in attempts:
        try:
            snd = make()
            try:
                rate = snd.specs[0]
            except Exception:
                rate = 48000
            try:
                data = snd.data()
            except Exception:
                data = snd.rechannel(1).data()    # some builds only decode mono
            return mono(data), rate
        except Exception as e:
            errors.append("%s: %s" % (label, e))
    # last resort: plain PCM WAV with the standard library
    try:
        import wave
        with wave.open(path, "rb") as w:
            rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            raw = w.readframes(n)
        if width == 2:
            a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        elif width == 1:
            a = (np.frombuffer(raw, dtype="u1").astype(np.float32) - 128.0) / 128.0
        elif width == 3:
            b = np.frombuffer(raw, dtype="u1").reshape(-1, 3).astype(np.int32)
            v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
            a = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32) / 8388608.0
        elif width == 4:
            a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
        else:
            raise ValueError("sample width %d" % width)
        a = np.abs(a)
        if ch > 1:
            a = a[: len(a) // ch * ch].reshape(-1, ch).max(axis=1)
        return a, rate
    except Exception as e:
        errors.append("wav: %s" % e)
    raise RuntimeError(" | ".join(errors))


def sound_envelope(sound, fps):
    """(peaks, rms) of the file for each frame, or None if it can't be decoded (reason in _decode_errors)."""
    import numpy as np
    path = bpy.path.abspath(sound.filepath, library=sound.library)
    key = (path, round(fps, 3), sound.name)
    if key in _env_cache:
        return _env_cache[key]
    try:
        a, rate = _read_samples(sound, path)
    except Exception as e:
        _decode_errors[sound.name] = str(e)
        _env_cache[key] = None
        return None
    _decode_errors.pop(sound.name, None)
    spf = rate / fps
    n = int(np.ceil(len(a) / spf))
    idx = (np.arange(len(a)) / spf).astype(np.int64)
    peaks = np.zeros(n, dtype=np.float32)
    np.maximum.at(peaks, idx, a)
    sq = np.bincount(idx, weights=a.astype(np.float64) ** 2, minlength=n)
    cnt = np.bincount(idx, minlength=n).clip(1)
    rms = np.sqrt(sq / cnt).astype(np.float32)
    _env_cache[key] = (peaks, rms)
    return _env_cache[key]


def scene_envelope(scene, f0, f1, use_rms=False, strips=None):
    """Loudest value of all unmuted sound strips for every scene frame f0..f1-1."""
    fps = scene.render.fps / scene.render.fps_base
    out = [0.0] * max(0, f1 - f0)
    for s in strips if strips is not None else sound_strips(scene):
        if s.mute:
            continue
        env = sound_envelope(s.sound, fps)
        if env is None:
            continue
        arr = env[1] if use_rms else env[0]
        vol = s.volume
        off = getattr(s, "sound_offset", 0.0) * fps
        lo, hi = max(f0, s.frame_final_start), min(f1, s.frame_final_end)
        for f in range(lo, hi):
            i = int(f - s.frame_start + off)
            if 0 <= i < len(arr):
                v = float(arr[i]) * vol
                if v > out[f - f0]:
                    out[f - f0] = v
    return out


_state = {"error": "", "draws": 0}   # shown in the panel to find out why a waveform is missing


def _draw_wave():
    try:
        _draw_wave_inner()
    except Exception as e:   # never let the draw handler die silently
        _state["error"] = "%s: %s" % (type(e).__name__, e)


def _draw_wave_inner():
    import gpu
    from gpu_extras.batch import batch_for_shader
    context = bpy.context
    scene = context.scene
    if not scene.anim2d_audio_wave:
        return
    strips = [s for s in sound_strips(scene) if not s.mute]
    if not strips:
        return
    region = context.region
    v2d = region.view2d
    x0 = v2d.region_to_view(0, 0)[0]
    x1 = v2d.region_to_view(region.width, 0)[0]
    f0, f1 = int(math.floor(x0)), int(math.ceil(x1)) + 1
    if f1 - f0 > 20000:
        return
    env = scene_envelope(scene, f0, f1, strips=strips)
    _state["draws"] += 1
    _state["error"] = ""
    scale = context.preferences.system.ui_scale
    hgt = scene.anim2d_audio_wave_height * scale
    y0 = 24 * scale
    mid = y0 + hgt / 2
    ppf = v2d.view_to_region(f0 + 1, 0, clip=False)[0] - v2d.view_to_region(f0, 0, clip=False)[0]
    bar = max(1.0, ppf * 0.7)
    tris = []
    for i, v in enumerate(env):
        if v <= 0.002:
            continue
        x = v2d.view_to_region(f0 + i, 0, clip=False)[0]
        h = max(1.0, min(1.0, v) * hgt / 2)
        a, b = x - bar / 2, x + bar / 2
        tris += [(a, mid - h), (b, mid - h), (b, mid + h), (a, mid - h), (b, mid + h), (a, mid + h)]
    gpu.state.blend_set("ALPHA")
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    bg = [(0, y0), (region.width, y0), (region.width, y0 + hgt), (0, y0), (region.width, y0 + hgt), (0, y0 + hgt)]
    shader.bind()
    shader.uniform_float("color", (0.0, 0.0, 0.0, 0.35))
    batch_for_shader(shader, "TRIS", {"pos": bg}).draw(shader)
    if tris:
        shader.uniform_float("color", (0.35, 0.8, 0.55, 0.9))
        batch_for_shader(shader, "TRIS", {"pos": tris}).draw(shader)
    gpu.state.blend_set("NONE")


class ANIM2D_OT_audio_import(bpy.types.Operator):
    """Add a dialogue or music file. You hear it while scrubbing, and its waveform shows in the Dope Sheet / Timeline"""
    bl_idname = "anim2d.audio_import"
    bl_label = "Import Audio"
    bl_options = {"REGISTER", "UNDO"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default=AUDIO_GLOB, options={"HIDDEN"})
    at_current: BoolProperty(name="Start at current frame", default=False)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        scene = context.scene
        se = scene.sequence_editor or scene.sequence_editor_create()
        channel = max([s.channel for s in se.strips_all], default=0) + 1
        start = scene.frame_current if self.at_current else scene.frame_start
        try:
            strip = se.strips.new_sound(os.path.basename(self.filepath), self.filepath, channel, start)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        strip.show_waveform = True
        scene.sync_mode = "AUDIO_SYNC"
        scene.use_audio_scrub = True
        if strip.frame_final_end - 1 > scene.frame_end:
            scene.frame_end = strip.frame_final_end - 1
        _tag_redraw(context)
        return {"FINISHED"}


class ANIM2D_OT_audio_remove(bpy.types.Operator):
    """Remove this audio from the scene"""
    bl_idname = "anim2d.audio_remove"
    bl_label = "Remove Audio"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty()

    def execute(self, context):
        se = context.scene.sequence_editor
        s = se.strips_all.get(self.name) if se else None
        if s is None:
            return {"CANCELLED"}
        se.strips.remove(s)
        _tag_redraw(context)
        return {"FINISHED"}


def draw_panel(layout, context):
    scene = context.scene
    layout.operator("anim2d.audio_import", icon="SOUND")
    col = layout.column(align=True)
    for s in sound_strips(scene):
        r = col.row(align=True)
        r.prop(s, "mute", text="", icon="HIDE_ON" if s.mute else "HIDE_OFF", emboss=False)
        r.label(text=s.name)
        r.prop(s, "volume", text="")
        r.operator("anim2d.audio_remove", text="", icon="X").name = s.name
    r = layout.row(align=True)
    r.prop(scene, "use_audio_scrub", text="Hear while dragging", toggle=True, icon="PLAY_SOUND")
    r.prop(scene, "anim2d_audio_wave", text="Waveform", toggle=True, icon="RNDCURVE")
    if scene.anim2d_audio_wave:
        layout.prop(scene, "anim2d_audio_wave_height", text="Waveform height")
        fps = scene.render.fps / scene.render.fps_base
        for s in sound_strips(scene):
            if sound_envelope(s.sound, fps) is None:
                layout.label(text="Cannot decode: " + s.name, icon="ERROR")
                why = _decode_errors.get(s.sound.name, "")
                if why:
                    box = layout.box()
                    for chunk in [why[k:k + 46] for k in range(0, min(len(why), 400), 46)]:
                        box.label(text=chunk)
        if _state["error"]:
            layout.label(text="Waveform error: " + _state["error"], icon="ERROR")
        elif _wave_handle is None:
            layout.label(text="Waveform drawing is not active", icon="ERROR")
        else:
            layout.label(text="Drawn %d times (open the Dope Sheet or Timeline)" % _state["draws"], icon="INFO")


classes = (ANIM2D_OT_audio_import, ANIM2D_OT_audio_remove)


def register_props():
    bpy.types.Scene.anim2d_audio_wave = BoolProperty(
        name="Waveform", description="Draw the audio waveform in the Dope Sheet and Timeline", default=True)
    bpy.types.Scene.anim2d_audio_wave_height = IntProperty(name="Waveform height", min=16, max=120, default=36)
    global _wave_handle
    if not bpy.app.background and _wave_handle is None:
        _wave_handle = bpy.types.SpaceDopeSheetEditor.draw_handler_add(_draw_wave, (), "WINDOW", "POST_PIXEL")


def unregister_props():
    global _wave_handle
    if _wave_handle is not None:
        bpy.types.SpaceDopeSheetEditor.draw_handler_remove(_wave_handle, "WINDOW")
        _wave_handle = None
    _env_cache.clear()
    _decode_errors.clear()
    del bpy.types.Scene.anim2d_audio_wave_height
    del bpy.types.Scene.anim2d_audio_wave

"""Snapshots y aplicación de controles fuera del callback del motor remoto."""

from dataclasses import replace
from math import log2


def deck_controls(deck):
    chain, eq = deck.effects, deck.effects.eq
    position = deck.gesture_timeline
    jog = deck._jog
    if jog is not None and jog.track is deck._track and jog.slip_position is not None:
        position = jog.slip_position
    return {
        "track": deck._track,
        "grid": deck._grid_assignment,
        "bpm": deck.bpm,
        "pitch": deck.pitch,
        "volume": deck.volume,
        "gain_db": deck.gain_db,
        "stem_bank": deck._stem_bank,
        "stem_controls": deck._stem_controls,
        "samples": deck.sampler.samples,
        "sample_gain": deck.sampler.gain,
        "hotcues": deck.hotcues,
        "autoloop_beats": deck.autoloop_beats,
        "restore_loop": deck._loop if deck._render_track is deck._track else None,
        "restore_loop_in": deck.loop_in_frame,
        "restore_position": position if deck._render_track is deck._track else 0.0,
        "effects": (
            eq.mode,
            (eq.low_db, eq.mid_db, eq.high_db, eq.low_mid_db, eq.high_mid_db),
            chain.enabled,
            chain.bypass,
            chain._fx_state,
            chain.lpf.cutoff,
            chain.hpf.cutoff,
            (chain.delay.time, chain.delay.mix, chain.delay.feedback),
            chain.reverb.mix,
        ),
    }


def controls_signature(state):
    return (
        id(state["track"]),
        id(state["grid"]),
        state["bpm"],
        state["pitch"],
        state["volume"],
        state["gain_db"],
        id(state["stem_bank"]),
        state["stem_controls"],
        tuple(id(sample) for sample in state["samples"]),
        state["sample_gain"],
        state["effects"],
    )


def _apply_controls(deck, state):
    deck._track, deck._grid_assignment = state["track"], state["grid"]
    deck.bpm, deck.volume = state["bpm"], state["volume"]
    if state.get("pitch_changed", True):
        deck.set_pitch(12 * log2(state["pitch"]))
    deck.set_gain_db(state["gain_db"])
    deck._stem_bank, deck._stem_controls = state["stem_bank"], state["stem_controls"]
    deck.sampler._samples = state["samples"]
    deck.sampler.gain = state["sample_gain"]
    chain, eq = deck.effects, deck.effects.eq
    mode, gains, enabled, bypass, fx, lowpass, highpass, delay, reverb = state[
        "effects"
    ]
    if eq.mode != mode:
        eq.set_mode(mode)
    names = ("low", "mid", "high", "low_mid", "high_mid")
    for band, value in zip(names, gains, strict=True):
        valid = band in ("low", "high") or (
            band in ("low_mid", "high_mid") if mode == "four_band" else band == "mid"
        )
        if valid and getattr(eq, band + "_db") != value:
            eq.set_band(band, value)
    chain.enabled, chain.bypass, chain._fx_state = enabled, bypass, fx
    if chain.lpf.cutoff != lowpass:
        chain.lpf.set_cutoff(lowpass)
    if chain.hpf.cutoff != highpass:
        chain.hpf.set_cutoff(highpass)
    chain.delay.time, chain.delay.mix, chain.delay.feedback = delay
    chain.reverb.mix = reverb


def apply_input(engine, packet):
    for name in ("A", "B"):
        deck = engine.deck_a if name == "A" else engine.deck_b
        state = packet["controls"].get(name)
        if state is not None:
            _apply_controls(deck, state)
        deck._commands.extend(packet["commands"].get(name, ()))
        deck.sampler._commands.extend(packet["sampler"].get(name, ()))
    if packet.get("mixer") is not None:
        engine.mixer._state = packet["mixer"]
    for name, track, reference in packet.get("sync", ()):
        target, master = (
            (engine.deck_a, engine.deck_b)
            if name == "A"
            else (engine.deck_b, engine.deck_a)
        )
        engine._sync_requests.append((target, master, track, reference))


def initialize_input(engine, packet):
    apply_input(engine, packet)
    for name, deck in (("A", engine.deck_a), ("B", engine.deck_b)):
        state = packet["controls"][name]
        deck._autoloop_beats = state["autoloop_beats"]
        pending = tuple(deck._commands)
        deck._commands.clear()
        for command, value in pending:
            deck._commands.append((command, value))
            deck._apply_commands()
            if command == "load" and value is deck._track:
                deck._cue_assignment = (
                    deck._track,
                    state["hotcues"],
                )
                deck._loop, deck._loop_in = (
                    state["restore_loop"],
                    state["restore_loop_in"],
                )
                deck.position = state["restore_position"]
    engine._apply_sync()


def deck_snapshot(deck):
    gesture, jog = deck._pad_gesture, deck._jog
    return {
        "track": deck._track,
        "render_track": deck._render_track,
        "position": deck.position,
        "playing": deck._render_playing,
        "pitch": deck.pitch,
        "rms": deck._rms,
        "sync_status": deck.sync_status,
        "autoloop_beats": deck.autoloop_beats,
        "loop": deck._loop,
        "loop_in": deck._loop_in,
        "pad_gesture": replace(gesture) if gesture else None,
        "jog": replace(jog) if jog else None,
        "cue_assignment": deck._cue_assignment,
        "cue_audition": deck._cue_audition,
        "cue_changes": tuple(deck.take_hotcue_changes()),
        "jog_render": deck.last_jog_render,
        "jog_release": deck.last_jog_release,
        "stem_rendering": deck.stem_rendering,
        "fx_levels": dict(deck.effects._fx_levels),
        "sample_active": deck.sampler.active_slots,
    }


def apply_snapshot(deck, state, allow_pitch):
    # Las ediciones persistibles se conservan incluso si cambió la pista local.
    deck._cue_changes.extend(state["cue_changes"])
    if state["track"] is not deck._track or state["render_track"] is not deck._track:
        return
    deck._render_track = state["render_track"]
    deck.position, deck._render_playing = state["position"], state["playing"]
    if allow_pitch:
        deck.pitch = state["pitch"]
    deck._rms, deck.sync_status = state["rms"], state["sync_status"]
    deck._autoloop_beats = state["autoloop_beats"]
    deck._loop, deck._loop_in = state["loop"], state["loop_in"]
    deck._pad_gesture, deck._jog = state["pad_gesture"], state["jog"]
    deck._cue_assignment, deck._cue_audition = (
        state["cue_assignment"],
        state["cue_audition"],
    )
    deck.last_jog_render, deck.last_jog_release = (
        state["jog_render"],
        state["jog_release"],
    )
    deck.stem_rendering = state["stem_rendering"]
    deck.effects._fx_levels = state["fx_levels"]
    deck.sampler.active_slots = state["sample_active"]

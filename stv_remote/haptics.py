"""A very short, light vibration when something is tapped (Android only)."""

from __future__ import annotations

import logging
from typing import Any

TICK_MS = 12  # one short tick
TICK_AMPLITUDE = 80  # of 255, where the phone lets us choose


class Haptics:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._vibrator: Any = None
        self._effect: Any = None
        self._broken = False

    def _setup(self) -> bool:
        if self._vibrator is not None:
            return True
        if self._broken:
            return False
        try:
            from java import cast, jclass  # type: ignore[import-not-found]  # Chaquopy only
        except ImportError:
            self._broken = True  # desktop: nothing to vibrate
            return False
        try:
            context = jclass("android.content.Context")
            version = jclass("android.os.Build$VERSION")
            activity = jclass("org.beeware.android.MainActivity").singletonThis
            if version.SDK_INT >= 31:
                manager = cast(jclass("android.os.VibratorManager"),
                               activity.getSystemService(context.VIBRATOR_MANAGER_SERVICE))
                vibrator = manager.getDefaultVibrator()
            else:
                vibrator = cast(jclass("android.os.Vibrator"),
                                activity.getSystemService(context.VIBRATOR_SERVICE))
            if vibrator is None or not vibrator.hasVibrator():
                self._broken = True
                return False
            if version.SDK_INT >= 26:
                effect = jclass("android.os.VibrationEffect")
                amplitude = (TICK_AMPLITUDE if vibrator.hasAmplitudeControl()
                             else effect.DEFAULT_AMPLITUDE)
                self._effect = effect.createOneShot(TICK_MS, amplitude)
            else:
                self._effect = TICK_MS  # old phones: plain duration
            self._vibrator = vibrator
            return True
        except Exception as exc:
            logging.getLogger(__name__).debug("No vibration: %s", exc)
            self._broken = True
            return False

    def tick(self) -> None:
        if not self.enabled or not self._setup():
            return
        try:
            self._vibrator.vibrate(self._effect)
        except Exception as exc:  # never let feedback break a tap
            logging.getLogger(__name__).debug("Vibration failed: %s", exc)
            self._broken, self._vibrator = True, None

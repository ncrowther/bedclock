from machine import Pin, PWM
import time


class Buzzer:
    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))

    def buzz(self, freq_hz=1500, duration_ms=200, volume=0.2):
        """
        freq_hz: Pitch in Hz (1000-2500 Hz is clearest for passive buzzers)
        duration_ms: How long the beep lasts in milliseconds
        volume: Duty cycle from 0.0 (silent) to 0.5 (max volume; 0.5 = 50% duty cycle)
        """
        duty = int(max(0.0, min(0.5, volume)) * 65535)
        self.pwm.freq(freq_hz)
        self.pwm.duty_u16(duty)
        time.sleep_ms(duration_ms)
        self.pwm.duty_u16(0)  # Silence buzzer


if __name__ == '__main__':
    buzzer = Buzzer(16)
    try:
        # Play 3 short beeps
        for _ in range(3):
            buzzer.buzz(freq_hz=1500, duration_ms=150, volume=0.1)
            time.sleep_ms(150)
    finally:
        buzzer.pwm.deinit()

# Wemos D1 Mini
from ds3231 import ds3231, I2C_PORT, I2C_SCL, I2C_SDA
import tm1638
import utime
import network
import ntptime
from machine import Pin
from buzzer import Buzzer
import config

DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
ALARM_HOUR = 8
ALARM_MINUTE = 0
WIFI_TIMEOUT_S = 5

tm = tm1638.TM1638(stb=Pin(0), clk=Pin(1), dio=Pin(2))
buzzer = Buzzer(16)
alarm_sounded = False
alarm_ringing = False
alarm_enabled = False  # toggled by button 1; shown on LED 1
sw1_was_down = False   # for detecting a fresh press of button 1
tm.led(0, int(alarm_enabled))
alarm_view = False     # True while the alarm time is shown and can be edited
brightness_level = 7   # 0 (dim) to 7 (bright), stepped by button 3; 7 = the driver's default
sw3_was_down = False   # for detecting a fresh press of button 3
sw4_was_down = False   # for detecting a fresh press of button 4
midnight_synced = False  # True once the midnight time sync has been tried for this midnight
temperature_view = False
current_temperature = None
current_humidity = None
current_weather_primary = None

rtc = ds3231(I2C_PORT, I2C_SCL, I2C_SDA)
utime.sleep_ms(200)

rtc.print_time(rtc.bus.readfrom_mem(rtc.address, rtc.start_reg, 7))  # prints the RTC date and time

# Load the alarm time and enabled flag saved in the DS3231, keeping the defaults if it holds invalid values
saved_hour, saved_minute, _, saved_enabled = rtc.get_alarm_time()
if saved_hour < 24 and saved_minute < 60:
    ALARM_HOUR = saved_hour
    ALARM_MINUTE = saved_minute
    alarm_enabled = saved_enabled
    tm.led(0, int(alarm_enabled))


def get_internet_time_weather():
    """Connect to WiFi and return ('HH:MM:SS,Weekday,YYYY-MM-DD', tempC, humidity, weatherPrimary).
    tempC and humidity are numbers, and weatherPrimary is text.
    Returns None if the internet is not available. WiFi is switched off again afterwards,
    whether or not the sync worked, to save power.
    LED 2 is lit once a sync has succeeded and stays lit after WiFi is switched off. It goes
    out when a new attempt starts and stays off if that attempt fails."""

    tm.clear()
    tm.show("WIFI")
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        if not wlan.isconnected():
            wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
            for _ in range(WIFI_TIMEOUT_S):
                if wlan.isconnected():
                    tm.show("Connect")
                    break
                print("Connecting to wifi...")
                utime.sleep_ms(1000)
            else:
                tm.show("NO WIFI")
                utime.sleep_ms(1000)                
                return None
        try:
            try:
                import urequests as requests
            except ImportError:
                import requests

            url = "https://data.api.xweather.com/conditions/high%20wycombe%2C%20uk?client_id={}&client_secret={}".format(
                config.XWEATHER_CLIENT_ID,
                config.XWEATHER_CLIENT_SECRET)
            response = requests.get(url)

            if response.status_code == 200:
                tm.show("WEATHER")
                data = response.json()
                if not data.get("success"):
                    print("Weather API error:", data.get("error"))
                    tm.show("NO WEATHER")
                    utime.sleep_ms(1000)
                    return None

                response_data = data.get("response", [])
                if not response_data:
                    print("Weather response contained no location data")
                    tm.show("NO WEATHER")
                    utime.sleep_ms(1000)
                    return None

                periods = response_data[0].get("periods", [])
                if not periods:
                    print("Weather response contained no periods")
                    tm.show("NO WEATHER")
                    utime.sleep_ms(1000)
                    return None

                date_time = periods[0].get("dateTimeISO")
                if not date_time:
                    print("Weather response contained no dateTimeISO")
                    tm.show("NO WEATHER")
                    utime.sleep_ms(1000)
                    return None

                date_part, time_part = date_time.split("T", 1)
                year, month, day = [int(value) for value in date_part.split("-")]
                hour, minute, second = [int(value) for value in time_part[:8].split(":")]

                if month < 3:
                    adjusted_year = year - 1
                    adjusted_month = month + 12
                else:
                    adjusted_year = year
                    adjusted_month = month
                century = adjusted_year // 100
                year_of_century = adjusted_year % 100
                weekday_index = (
                    day
                    + (13 * (adjusted_month + 1) // 5)
                    + year_of_century
                    + (year_of_century // 4)
                    + (century // 4)
                    + (5 * century)
                ) % 7
                weekday = DAYS[(weekday_index + 5) % 7]
                temp_c = periods[0].get("tempC")
                humidity = periods[0].get("humidity")
                weather_primary = periods[0].get("weatherPrimary")
                if weather_primary:
                    weather_primary = ''.join(
                        character for character in weather_primary
                        if character.isalpha())

                tm.show("WEATHER")
                utime.sleep_ms(1000)
                internet_time = '{:02d}:{:02d}:{:02d},{},{:04d}-{:02d}-{:02d}'.format(
                    hour, minute, second, weekday, year, month, day)
                return (internet_time, temp_c, humidity, weather_primary)
            else:
                print("Failed to fetch weather data. Status code:", response.status_code)
                tm.show("NO WEATHER")
                utime.sleep_ms(1000)
                return None
        except (Exception, OSError) as e:
            print("Error fetching weather data:", e)
            tm.show("NO WEATHER")
            utime.sleep_ms(1000)
            return None
    finally:
        wlan.disconnect()
        wlan.active(False)


weather = get_internet_time_weather()
if weather:
    rtc.set_time(weather[0])
    current_temperature = weather[1]
    current_humidity = weather[2]
    current_weather_primary = weather[3]
    print("Temperature C:", current_temperature)
    print("Humidity:", current_humidity)
    print("Weather:", current_weather_primary)
else:
    print("Weather/time data not available, skipping rtc.set_time")


def show_time():
    """Display the current time as HH-MM (centred, padded to 8 digits) on the 8 digit display."""
    _, _, _, _, hour, minute, _ = rtc.get_time()
    tm.show('  {:02d}-{:02d} '.format(hour, minute))


def show_date():
    """Display the current date as DD-MM-YY on the 8 digit display."""
    year, month, day, _, _, _, _ = rtc.get_time()
    tm.show('{:02d}-{:02d}-{:02d}'.format(day, month, year % 100))


def show_weather():
    """Display the latest temperature, humidity and weather description."""
    global temperature_view
    if current_temperature is None:
        tm.show("No Temp")
        temperature_view = False
        return
    else:
        temperature_text = " {:.0f}".format(current_temperature)

    if current_humidity is None:
        humidity_text = "Humidity unavailable"
    else:
        humidity_text = " {:.0f}".format(current_humidity)

    weather_text = current_weather_primary if current_weather_primary else "Weather unavailable"
    tm.scroll(" {}C {}rh {}".format(
        temperature_text, humidity_text, weather_text), delay=250)
    temperature_view = False


def alarm():
    """Start the buzzer at ALARM_HOUR:ALARM_MINUTE (if enabled) and keep it going until any button is pressed."""
    global alarm_sounded, alarm_ringing
    _, _, _, _, hour, minute, _ = rtc.get_time()
    if alarm_enabled and hour == ALARM_HOUR and minute == ALARM_MINUTE:
        if not alarm_sounded:
            alarm_sounded = True
            alarm_ringing = True
    else:
        alarm_sounded = False  # re-arm once the alarm minute has passed

    if alarm_ringing:
        if tm.keys():  # any button stops the alarm
            alarm_ringing = False
        else:
            buzzer.buzz(freq_hz=1500, duration_ms=150, volume=0.1)


def sync_at_midnight():
    """At 00:00 reset the DS3231 date and time from internet time. Tried once per midnight;
    if the internet is not available the DS3231 time is left alone."""
    global midnight_synced, current_temperature, current_humidity, current_weather_primary
    _, _, _, _, hour, minute, _ = rtc.get_time()
    if hour == 0 and minute == 0:
        if not midnight_synced:
            midnight_synced = True
            weather = get_internet_time_weather()
            if weather:
                rtc.set_time(weather[0])
                current_temperature = weather[1]
                current_humidity = weather[2]
                current_weather_primary = weather[3]
                print("Temperature C:", current_temperature)
                print("Humidity:", current_humidity)
                print("Weather:", current_weather_primary)
            else:
                print("Weather/time data not available, skipping midnight rtc.set_time")
    else:
        midnight_synced = False  # re-arm for the next midnight


def save_alarm_time():
    """Write ALARM_HOUR:ALARM_MINUTE and the alarm_enabled flag to the DS3231 using set_alarm_time."""
    rtc.set_alarm_time('{:02d}:{:02d}:00'.format(ALARM_HOUR, ALARM_MINUTE), alarm_enabled)


def set_alarm():
    """Handle the alarm buttons.
    Each press of button 1 (SW1) steps through three states:
      alarm off -> alarm on and alarm time shown (for setting) -> alarm on, clock shown -> alarm off ...
    LED 1 is lit while the alarm is enabled. The alarm time and flag are saved to the DS3231
    whenever the alarm view is left or the alarm is switched off.
    While the alarm time is shown, button 2 (SW2) adds an hour and
    button 3 (SW3) adds a minute. Holding a button repeats.
    A press that stops a ringing alarm does not change anything.
    Returns True while the alarm time is being shown."""
    global ALARM_HOUR, ALARM_MINUTE, alarm_enabled, alarm_view, sw1_was_down
    keys = tm.keys()

    sw1_down = bool(keys & 1)  # SW1
    if sw1_down and not sw1_was_down and not alarm_ringing:  # new press, not a held button
        if alarm_view:  # finished setting: back to the clock, alarm stays on
            alarm_view = False
            save_alarm_time()
        elif alarm_enabled:  # switch the alarm off
            alarm_enabled = False
            tm.led(0, 0)
            save_alarm_time()
        else:  # switch the alarm on and show its time so it can be set
            alarm_enabled = True
            alarm_view = True
            tm.led(0, 1)
    sw1_was_down = sw1_down

    if alarm_view:
        if keys & 2:  # SW2
            ALARM_HOUR = (ALARM_HOUR + 1) % 24
        if keys & 4:  # SW3
            ALARM_MINUTE = (ALARM_MINUTE + 1) % 60
    return alarm_view


def adjust_brightness():
    """A press of button 3 (SW3) raises the display brightness from 0 to 7, then wraps back to 0.
    The level is passed straight to the TM1638 brightness setting.
    SW3 sets the alarm minute while the alarm time is showing, so it does not change the
    brightness then. A press that stops a ringing alarm does not change the brightness."""
    global brightness_level, sw3_was_down
    sw3_down = bool(tm.keys() & 4)  # SW3
    if sw3_down and not sw3_was_down and not alarm_ringing and not alarm_view:  # new press, not a held button
        brightness_level = (brightness_level + 1) % 8
        tm.brightness(brightness_level)
    sw3_was_down = sw3_down


def adjust_weather_view():
    """Start one weather display with a fresh press of button 4 (SW4)."""
    global temperature_view, sw4_was_down
    global current_temperature, current_humidity, current_weather_primary
    sw4_down = bool(tm.keys() & 8)  # SW4
    if sw4_down and not sw4_was_down:
        latest_weather = get_internet_time_weather()
        if latest_weather:
            rtc.set_time(latest_weather[0])
            current_temperature = latest_weather[1]
            current_humidity = latest_weather[2]
            current_weather_primary = latest_weather[3]
        temperature_view = True
    sw4_was_down = sw4_down


def show_alarm():
    """Display the alarm time as 'AL HH-MM' on the 8 digit display."""
    tm.show('AL {:02d}-{:02d}'.format(ALARM_HOUR, ALARM_MINUTE))

while True:
    adjust_brightness()
    adjust_weather_view()
    alarm_setting = set_alarm()
    if temperature_view:
        show_weather()
    elif alarm_setting:  # alarm time is being shown/edited
        show_alarm()
    elif tm.keys() & 2:  # button 2 (SW2) held down
        show_date()
    else:
        show_time()

    alarm()
    sync_at_midnight()
    utime.sleep_ms(200)



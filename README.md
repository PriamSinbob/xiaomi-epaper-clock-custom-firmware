# xiaomi-epaper-clock-custom-firmware

Calendar for the Xiaomi LYWSD02 ePaper clock.

![The clock with humidity, and the three layouts with the date](preview.png)

Xiaomi's firmware 1.1.2_0097 for the LYWSD02 with the Dialog chip (Bluetooth name `LYWSD02`), changed so that it shows date and weekday in place of the humidity. Installed on one real clock so far: the update went through at the first attempt and the clock shows the new display. Everything else was only tested in an emulator. You install it at your own risk.

The installer is a single page, `lywsd02-calendar.html`, for Chrome or Edge on a computer with Bluetooth. Brave switches Bluetooth off for web pages, there it does not work without changing `brave://flags`. It is not in this repository, because it contains Xiaomi's firmware. `web/make.py` builds it, see below. Keep the finished page for yourself.

## What is changed
437 of 70,556 bytes. `firmware/build.py` lists every place and checks the old bytes before it replaces them.

- The code for the date (`firmware/date.c`, 358 bytes) stands where five error messages for Xiaomi's developers were. The five calls that printed them are gone.
- The clock face calls it where it drew the humidity. A change of the humidity alone no longer updates the display.
- The weekday letters use three signs that otherwise only the countdown of Xiaomi's app needs. They are put back before a countdown is drawn.
- The manufacturer name (characteristic 0x2A29) is `LYWSD02-cal1-1`, `-2` or `-3`, with the layout at the end, instead of `miaomiaoce.com`.

Everything else, Bluetooth and the update service included, is Xiaomi's code, byte for byte.

## Build and test
Needs `arm-none-eabi-gcc`, Python 3 with `unicorn`, Node with Playwright, and Xiaomi's update image `stock.img` (70,620 bytes, SHA-256 `674401d81d98481353b3bf2f192dcc08fa778648e3b7970953e5cc159b2043d0`).

    python3 web/make.py stock.img lywsd02-calendar.html
    python3 tests/test_firmware.py stock.img                         # half a minute
    node tests/test_page.js stock.img lywsd02-calendar.html          # one minute

- `test_firmware.py` runs the original and the changed program side by side and reads the simulated glass: every day from 2018 to 2060, midnights, temperatures, units, battery, countdown, all five display types.
- `test_page.js` uses the page in a browser. Its packets go through Xiaomi's own update receiver into a simulated flash memory, the clock starts from there, and the glass is read again. Also broken connections, damaged packets, small packets, and clocks that it has to refuse.

Not simulated: the radio, the boot loader's machine code (only its rules), the chip's ROM (replaced by short functions), sensor and time chip. Drawing the date takes the stack 32 bytes deeper than the original clock face (160 instead of 128 bytes). The same task uses 460 bytes when it prints a message, in both programs.

## Thanks
The MIT licences are in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

- [hsw/LYWSD02-open](https://github.com/hsw/LYWSD02-open) (MIT): the display's lines, the Bluetooth services, the rules of the boot loader
- [Rain92/lywsd02-dialog-battery-saver](https://github.com/Rain92/lywsd02-dialog-battery-saver) (MIT): entry points of the update receiver, how to reach the clock
- [ngleanh/LYWSD02-BTHome](https://github.com/ngleanh/LYWSD02-BTHome): the order of the update steps on a real clock, and the copy of Xiaomi's image
- [pvvx/ATC_MiThermometer](https://github.com/pvvx/ATC_MiThermometer): the first work on these clocks, and firmware for the newer version with the Telink chip

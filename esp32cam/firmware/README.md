# Camera firmware for the setup page

These four files are `esp32cam.ino` compiled for the ESP32-S3-CAM N16R8 without a `secrets.h`
(the setup page sends the Wi-Fi settings over USB after flashing). The setup page
(https://vision-vest.vercel.app/setup.html) writes them at these addresses:

| File | Address |
|---|---|
| bootloader.bin | 0x0 |
| partitions.bin | 0x8000 |
| boot_app0.bin | 0xe000 |
| app.bin | 0x10000 |

Board: esp32:esp32:esp32s3 (core 4.0.0), FlashSize=16M, PSRAM=opi, PartitionScheme=huge_app,
USB CDC On Boot disabled. To rebuild after changing the sketch (without secrets.h in the folder):

    arduino-cli compile --fqbn esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,PartitionScheme=huge_app --output-dir out esp32cam
    copy out/esp32cam.ino.bootloader.bin -> bootloader.bin, out/esp32cam.ino.partitions.bin -> partitions.bin,
    out/esp32cam.ino.bin -> app.bin, <esp32 core>/tools/partitions/boot_app0.bin -> boot_app0.bin
    then: node cloud/scripts/update_firmware.mjs

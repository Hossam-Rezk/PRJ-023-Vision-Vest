// camera_pins.h - camera pin map for the ESP32-S3-CAM board (all camera pins in ONE block).
//
// This board (ESP32-S3-CAM, S3-N16R8 module, micro-SD slot, headers EN/TXD/RXD/IO19/IO20/IO0/GND/3V3
// and IO41/IO40/IO39/IO38/IO47/IO14/GND/5V) uses the same camera wiring as Espressif's ESP32-S3-EYE.
// Evidence: every GPIO used below is hidden under the board; the header pins are exactly the free ones.
// NOT confirmed with the seller's schematic. If the serial monitor prints "camera init failed",
// get the seller's pin table and change only the numbers below.
//
// Not usable for anything else on this board: GPIO 4-13, 15-18 (camera), 35-37 (octal PSRAM),
// 38-40 (micro-SD, only if a card is used), 48 (RGB LED), 43/44 (TXD/RXD to the programmer base).
#pragma once

#define PWDN_GPIO_NUM   -1
#define RESET_GPIO_NUM  -1
#define XCLK_GPIO_NUM   15
#define SIOD_GPIO_NUM    4
#define SIOC_GPIO_NUM    5
#define Y9_GPIO_NUM     16
#define Y8_GPIO_NUM     17
#define Y7_GPIO_NUM     18
#define Y6_GPIO_NUM     12
#define Y5_GPIO_NUM     10
#define Y4_GPIO_NUM      8
#define Y3_GPIO_NUM      9
#define Y2_GPIO_NUM     11
#define VSYNC_GPIO_NUM   6
#define HREF_GPIO_NUM    7
#define PCLK_GPIO_NUM   13

#define LED_PIN         48   // onboard RGB (WS2812) LED. Set to -1 if your board has none.

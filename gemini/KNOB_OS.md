# Knob OS --- Project Definition

**Project status:** Architecture and hardware bring-up in progress\
**Target hardware:** Waveshare ESP32-S3-Knob-Touch-LCD-1.8\
**Primary runtime:** MicroPython\
**Working project name:** Knob OS

------------------------------------------------------------------------

## 1. Project vision

Build a small, room- or context-aware application platform for the
Waveshare ESP32-S3 Knob.

The knob is not intended to be a dedicated Home Assistant remote, an
ESPHome device, or a single-purpose lighting controller. It is a generic
device that runs MicroPython applications downloaded and configured for
its current environment.

The device should:

1.  Connect to a network and obtain its configuration.
2.  Determine which capabilities are required in its current room or
    context.
3.  Identify and load the Python applications that provide those
    capabilities.
4.  Obtain application-specific configuration, including the provider
    and provider settings.
5.  Present a useful graphical interface.
6.  Accept rotary encoder and, where appropriate, touch input.
7.  Communicate with external services and devices through independent
    providers.
8.  Refresh configuration and application updates without requiring a
    new firmware build for ordinary application changes.

A living-room knob might offer music, television, lighting, and
curtains. A bedroom knob might offer music and lighting. A knob used in
a Tesla might load vehicle-related functionality through a S3XY
Commander integration and perhaps weather. The same runtime and hardware
can serve all of these contexts.

**Core principle:** the firmware is a generic application host. Room
configuration determines what the device does. Applications implement
user-facing capabilities. Providers connect those applications to
external services and devices.

## 2. Goals

### 2.1 Primary goals

-   Run Python applications directly on the ESP32-S3.
-   Download configuration and application code to the knob.
-   Support multiple capabilities through one application.
-   Allow an application to use different providers without embedding
    every integration in the application.
-   Keep applications independent of one another.
-   Provide a simple graphics and input API to application authors.
-   Keep the runtime small enough for the ESP32-S3's memory constraints.
-   Make it possible to add or update applications without rebuilding
    firmware.
-   Avoid requiring Home Assistant or any other single ecosystem.
-   Keep the application model independent of the eventual graphics
    library.

### 2.2 Explicit non-goals

-   Do not make ESPHome the application platform.
-   Do not make Home Assistant a required dependency.
-   Do not create a separate application for every individual entity or
    control.
-   Do not require a heavyweight widget framework for ordinary
    application screens.
-   Do not require application developers to understand ESP-IDF, C,
    display-controller initialization, or firmware builds.
-   Do not build a general-purpose desktop/mobile GUI framework.
-   Do not make .NET MAUI the device runtime. MAUI targets conventional
    desktop and mobile platforms, not the ESP32-S3. Embedded .NET
    alternatives could be evaluated separately, but MicroPython is the
    current direction.

## 3. Target hardware

The initial target is the **Waveshare ESP32-S3-Knob-Touch-LCD-1.8**.

Known board characteristics:

  -----------------------------------------------------------------------
  Item                                Current understanding
  ----------------------------------- -----------------------------------
  Main MCU                            ESP32-S3R8

  Flash                               16 MB

  PSRAM                               8 MB

  Display resolution                  360 × 360

  Display interface                   QSPI

  Touch controller                    CST816-family; board
                                      documentation/reference identifies
                                      CST816D

  Rotary input                        Rotary encoder and push button

  Connectivity                        Wi-Fi and Bluetooth capabilities of
                                      ESP32-S3

  Haptics/audio                       Board includes additional hardware;
                                      exact integration is not part of
                                      the initial milestone
  -----------------------------------------------------------------------

### 3.1 Known display and touch pin references

The following pin map has been collected from project/hardware
references and must be verified against the exact board revision and the
selected firmware driver before being treated as final:

  Signal                GPIO
  ------------------- ------
  LCD QSPI CS             14
  LCD QSPI clock          13
  LCD QSPI data 0         15
  LCD QSPI data 1         16
  LCD QSPI data 2         17
  LCD QSPI data 3         18
  LCD reset               21
  LCD backlight           47
  I²C SDA                 11
  I²C SCL                 12
  Touch reset             10
  Touch interrupt          9
  Touch I²C address     0x15

Encoder pins and other peripheral assignments must be verified from the
board schematic and known-working examples. Do not guess them.

### 3.2 Display-controller discrepancy

Display-controller identification must be resolved before finalizing the
driver:

-   Existing work and Waveshare-related references have referred to the
    display as **ST77916**.
-   The KnobCaster project and some alternative driver work refer to
    **SH8601**.
-   These controller names and initialization sequences must not be
    treated as interchangeable.
-   The actual panel/controller, required initialization sequence, QSPI
    mode, pixel format, rotation, and memory-window behavior must be
    confirmed from the exact board revision and a known-working
    implementation.

The KnobCaster repository is useful as a hardware reference, but it is
an ESP-IDF/LVGL firmware project, not a MicroPython application. Its
Python tooling (for example, host-side build and image-processing
dependencies) does not mean it runs Python applications on the ESP32.

## 4. Software architecture

The system has four main layers:

1.  **Device runtime** --- permanent MicroPython-based foundation.
2.  **Applications** --- downloadable Python modules that implement
    user-facing capabilities.
3.  **Providers** --- integrations that communicate with services, APIs,
    or nearby devices.
4.  **Configuration** --- describes the room/context, enabled
    capabilities, application mapping, and provider settings.

``` text
                    Configuration service
                            |
                       Wi-Fi / HTTP
                            |
+------------------------------------------------------+
|                    Knob OS Runtime                   |
|                                                      |
|  Configuration manager     Application manager       |
|  Graphics abstraction      Input / navigation        |
|  Network services          Provider support          |
|  Storage / update manager  Logging / diagnostics     |
|                                                      |
|        Download, validate, load and run apps          |
+---------------------------+--------------------------+
                            |
                 Application modules
                            |
       +--------------------+--------------------+
       |                    |                    |
    media.py            lighting.py           weather.py
       |                    |                    |
  +----+-----+          +---+----+          +----+------+
  |          |          |        |          |           |
Music      TV         Home     Other      Weather    Other
Assistant  provider   Assistant provider   API        provider
provider
```

The diagram is conceptual. The implementation should remain lightweight;
it does not require a large service framework or a complex
dependency-injection system.

## 5. Configuration model

Configuration describes the device's current room or context and
declares capabilities. A capability points to an application and
identifies the provider and settings needed for that capability.

### 5.1 Living-room example

The living room needs music and TV controls. Both capabilities are
provided by the same application, `media.py`, but use different
providers.

``` yaml
room: living_room

capabilities:
  - name: music
    app: media.py
    configinfo:
      provider: music_assistant

  - name: tv
    app: media.py
    configinfo:
      provider: home_assistant
      entity: media_player.living_room_tv
```

The runtime should load `media.py` once and pass it the configuration
for both capabilities.

### 5.2 Bedroom example

``` yaml
room: bedroom

capabilities:
  - name: music
    app: media.py
    configinfo:
      provider: music_assistant

  - name: lights
    app: lighting.py
    configinfo:
      provider: home_assistant
      entities:
        - light.bedroom
```

### 5.3 Tesla/context example

``` yaml
room: tesla

capabilities:
  - name: vehicle
    app: tesla.py
    configinfo:
      provider: s3xy_commander

  - name: weather
    app: weather.py
    configinfo:
      provider: weather_service
      location: home
      forecast_days: 10
```

The Tesla example is an architectural illustration, not a claim that the
S3XY Commander protocol or all required vehicle operations have been
implemented. Its actual connection method, supported commands, pairing,
permissions, and Bluetooth coexistence behavior must be investigated.

### 5.4 Configuration design principles

-   `room` identifies the device's assigned context. It is a label, not
    a hardcoded behavior.
-   `capabilities` is the list of functions enabled in that context.
-   `name` is the capability identifier.
-   `app` identifies the Python application responsible for
    presenting/handling the capability.
-   `configinfo` contains settings for that capability, including
    provider selection and provider-specific configuration.
-   The same application may appear in multiple capability entries.
-   The runtime groups entries by application and loads each application
    only once.
-   Applications receive only their relevant configuration.
-   Applications must tolerate optional capabilities and settings being
    absent.
-   A capability may be provided by different applications in different
    configurations if the application contract supports it.
-   Configuration format should be versioned so future changes can be
    handled safely.

The exact configuration schema, validation rules, and remote
configuration endpoint remain to be finalized.

## 6. Application model

Applications are independent Python modules. An application can
implement one or more related capabilities.

Examples:

  -----------------------------------------------------------------------
  Application                         Possible capabilities
  ----------------------------------- -----------------------------------
  `media.py`                          music, TV, media playback

  `lighting.py`                       lights, brightness, color, scenes

  `climate.py`                        temperature, thermostat, fan

  `weather.py`                        current conditions, hourly
                                      forecast, multi-day forecast

  `curtains.py`                       curtain/blind position and control

  `tesla.py`                          vehicle status, climate, charging,
                                      supported vehicle controls
  -----------------------------------------------------------------------

These are examples, not a fixed list of built-in applications.

### 6.1 Proposed application contract

The runtime should expose a small, documented lifecycle. The precise API
is to be designed and tested, but should cover:

  -----------------------------------------------------------------------
  Lifecycle operation                 Responsibility
  ----------------------------------- -----------------------------------
  `setup(config, services)`           Initialize the app with its grouped
                                      configuration and runtime services

  `render(...)`                       Draw the current application screen

  `handle_input(event)`               Respond to encoder, button, or
                                      touch input

  `update(...)`                       Refresh state or process
                                      asynchronous data updates

  `cleanup()`                         Release resources when the app is
                                      unloaded
  -----------------------------------------------------------------------

This is a proposed contract, not an existing implemented API.

Applications should not directly own or reinitialize the display
hardware. They should use the runtime's graphics abstraction. Similarly,
applications should use shared input and networking services rather than
independently configuring hardware.

### 6.2 Multiple capabilities in one application

`media.py` is the important example. It may receive:

``` python
{
    "music": {
        "provider": "music_assistant"
    },
    "tv": {
        "provider": "home_assistant",
        "entity": "media_player.living_room_tv"
    }
}
```

The app can then expose a music view, a TV view, or a combined media
navigation experience. The room configuration determines which
capabilities are present.

The runtime should not load two copies of `media.py` simply because two
capabilities reference it.

### 6.3 Application independence

-   An app must not assume that another app is installed.
-   Apps should not import one another as a normal dependency.
-   Shared behavior belongs in the runtime or a separately versioned
    shared module.
-   App-specific settings are supplied by configuration.
-   An app should report missing configuration or unavailable providers
    clearly rather than crashing the whole runtime.
-   An app should be able to be updated independently of the firmware
    and other apps.

## 7. Provider model

Providers are integration modules that connect an application capability
to an external system.

An application describes the user experience and the operation it needs.
The provider performs the service-specific communication.

Examples:

  -----------------------------------------------------------------------
  Provider                            Possible use
  ----------------------------------- -----------------------------------
  Home Assistant                      Lights, TV/media player, curtains,
                                      climate, and other HA
                                      entities/services

  Music Assistant                     Music players, playback state,
                                      track information, and volume

  Weather service                     Current conditions and forecasts

  S3XY Commander                      Supported Tesla/vehicle information
                                      and controls over its supported
                                      connection

  Other HTTP/API provider             Public or private network services

  Local device provider               Direct communication with nearby
                                      hardware
  -----------------------------------------------------------------------

Home Assistant is one provider among many. The platform must remain
useful when Home Assistant is absent.

Provider modules may be shared by multiple applications. For example, a
Home Assistant provider could serve both `lighting.py` and `media.py`.

Provider interfaces should be small and capability-oriented. Avoid
designing a universal integration framework before real applications
demonstrate what is needed.

## 8. Runtime responsibilities

The runtime is the permanent foundation installed on the knob.

Its responsibilities include:

### 8.1 Boot and configuration

1.  Start MicroPython.
2.  Initialize required hardware and runtime services.
3.  Connect to the configured network, using a defined setup/recovery
    path if credentials or connectivity are missing.
4.  Retrieve the device's configuration.
5.  Validate configuration and compatibility.
6.  Determine the distinct applications required by the configured
    capabilities.
7.  Ensure required application/provider modules are available locally.
8.  Initialize the applications and present the resulting interface.

### 8.2 Application management

-   Download missing or updated application modules.
-   Track installed application versions.
-   Load each required app once.
-   Pass grouped capability configuration to each app.
-   Switch between application views.
-   Unload applications when appropriate.
-   Handle unavailable downloads, missing modules, incompatible app
    versions, and app exceptions.
-   Preserve a known-good runtime and last valid configuration when an
    update fails.

### 8.3 Graphics and input

The runtime owns the display and input hardware. Applications use a
stable, simple API.

The graphics abstraction should initially support the practical
primitives needed by the applications:

-   Clear/fill screen.
-   Draw pixel.
-   Draw line.
-   Draw outline and filled rectangle.
-   Draw outline and filled circle.
-   Render text with selectable fonts and colors.
-   Render images/bitmaps where useful.
-   Manage clipping, rotation, and screen dimensions where required.

The encoder abstraction should provide:

-   Rotation direction or delta.
-   Button press/release and, if useful, long press.
-   Touch events if the application needs them.

Do not require applications to know display-controller commands, QSPI
details, DMA behavior, or GPIO pin assignments.

### 8.4 Networking and communications

The runtime should provide common networking facilities where practical:

-   Wi-Fi connection and status.
-   HTTP/HTTPS requests.
-   Configuration and application downloads.
-   Time synchronization.
-   Common error reporting.

Bluetooth should be exposed through a capability/service layer as
required by real applications. The Tesla/S3XY Commander use case will
help define this. Do not assume Wi-Fi and Bluetooth can be used
concurrently without testing the ESP32-S3 hardware, firmware stack, and
target peripheral behavior.

### 8.5 Storage

The runtime needs a simple on-device layout for:

-   Runtime files.
-   Installed applications.
-   Provider modules.
-   Device configuration/cache.
-   Credentials or secrets.
-   Logs and diagnostic information.

Secrets must not be committed to the application repository or embedded
in public application packages. The storage and security approach for
credentials must be designed before connecting real accounts or vehicle
controls.

## 9. Graphics-library strategy

The desired development experience is simple Python application code
that draws graphics and handles input. The project should not become a
graphics-framework maintenance project.

### 9.1 Current preferred direction: MicroPython with LVGL

LVGL remains a strong candidate because it provides a mature graphics
engine, widgets, drawing, and a larger ecosystem. The original
`lvgl_micropython` project and its development branch have already been
investigated.

However, the current build/display integration has been difficult. The
project has encountered issues around the ESP32-S3 build, display driver
integration, display-controller behavior, and LVGL API usage.

Do not assume the current firmware is known-good. Do not claim that the
display or LVGL is fully working until a repeatable test proves it.

### 9.2 Keep the application API independent

Even if LVGL is selected, applications should call the project's own
small graphics API rather than scattering LVGL-specific calls throughout
every app.

That keeps the application model portable if the display backend changes
later.

### 9.3 Lightweight alternative

MicroPython's built-in `framebuf` is a possible simpler drawing
foundation. It provides basic framebuffer graphics but does not itself
provide a complete GUI, display driver, or application/navigation
system.

Other MicroPython graphics drivers may be useful references, but their
board pin configuration and controller support must be verified against
this exact Waveshare knob.

### 9.4 Decision rule

Choose the simplest graphics stack that can reliably provide:

-   The required display output.
-   Acceptable performance and memory use.
-   Text and basic drawing.
-   Encoder-driven application navigation.
-   A stable Python-facing API.

Do not choose a framework merely because it has the largest feature
list.

## 10. Firmware and hardware bring-up strategy

Hardware bring-up is separate from application-platform development.

The firmware work should be staged and each stage should have a
repeatable test.

### Stage 1 --- Confirm hardware and firmware target

-   Confirm the exact Waveshare board revision.
-   Confirm the correct ESP32-S3 USB interface and USB-C orientation for
    flashing the main MCU.
-   Confirm flash and PSRAM configuration.
-   Confirm the actual display controller and panel initialization
    sequence.
-   Confirm QSPI pin mapping and pixel format.
-   Confirm encoder pin mapping from authoritative board documentation
    or a known-working implementation.

### Stage 2 --- Prove the display independently

Before involving the application manager or complex UI:

-   Initialize the display.
-   Clear it to a known color.
-   Draw a few solid color blocks.
-   Draw text.
-   Draw a circle and rectangle.
-   Verify orientation, coordinates, colors, and full-screen refresh.
-   Confirm repeated drawing does not corrupt the display.

Use small, deterministic test scripts. Avoid diagnosing display
transport, LVGL object creation, and application navigation
simultaneously.

### Stage 3 --- Prove graphics-library integration

-   Build the selected MicroPython firmware.
-   Confirm the required graphics module imports.
-   Create a minimal screen.
-   Verify text and primitive drawing.
-   Confirm that a Python script can control the display after firmware
    is flashed.

### Stage 4 --- Prove encoder and touch

-   Read encoder movement.
-   Read the encoder button.
-   Verify direction and debounce behavior.
-   Test touch separately if needed.
-   Present a simple selection screen and change a value with the
    encoder.

### Stage 5 --- Prove application execution

-   Run a local `main.py`.
-   Load one application module.
-   Pass a small configuration object.
-   Render the application.
-   Handle encoder input.
-   Switch away and clean up.

### Stage 6 --- Prove remote configuration and app delivery

-   Retrieve a configuration from a development server.
-   Download one application.
-   Store it locally.
-   Load and execute it.
-   Change configuration to require a different app.
-   Update an app without rebuilding firmware.

## 11. Repository structure

A proposed repository layout:

``` text
knob-os/
├── README.md
├── project.md
├── docs/
│   ├── hardware.md
│   ├── development-setup.md
│   ├── build-and-flash.md
│   ├── architecture.md
│   ├── application-development.md
│   └── troubleshooting.md
│
├── firmware/
│   ├── board/
│   ├── display/
│   └── micropython/
│
├── runtime/
│   ├── boot.py
│   ├── main.py
│   ├── config_manager.py
│   ├── app_manager.py
│   ├── graphics.py
│   ├── input.py
│   ├── network.py
│   └── storage.py
│
├── apps/
│   ├── media.py
│   ├── lighting.py
│   ├── weather.py
│   ├── curtains.py
│   └── tesla.py
│
├── providers/
│   ├── home_assistant.py
│   ├── music_assistant.py
│   ├── weather_service.py
│   └── s3xy_commander.py
│
├── config-examples/
│   ├── living-room.yaml
│   ├── bedroom.yaml
│   └── tesla.yaml
│
└── tests/
    ├── display/
    ├── input/
    ├── runtime/
    └── apps/
```

This is a target structure, not a requirement to create every directory
immediately. Keep the initial implementation small and grow it as
working functionality is added.

The firmware/build source may remain in a separate upstream checkout or
submodule while the project is being proven. Avoid copying large
upstream projects into this repository without a reason.

## 12. Development environment and build documentation

The project has been developed across Mac and Raspberry Pi environments.
The intended repeatable build environment for the final documented
workflow is the **Raspberry Pi 5**.

The repository must include a practical setup guide before the project
is considered complete. It must document:

-   Raspberry Pi 5 development environment setup.
-   Required tools and dependencies.
-   Obtaining and configuring the source.
-   Building the actual firmware.
-   Flashing the correct ESP32-S3 USB interface/orientation.
-   Initial display and input verification.
-   Recovery steps if flashing or initial startup fails.

**Important:** The guide must describe the commands and process that
actually produced the final working firmware. Do not document guessed,
stale, or unverified commands as though they were tested. Record
toolchain versions and build configuration from the successful build.

## 13. Download, update, and failure behavior

Application delivery is a core requirement, not an optional later
convenience.

The runtime should eventually support:

-   A device identity and configuration lookup.
-   A configuration version or revision.
-   An application manifest containing app name, version,
    compatibility/API version, and required modules.
-   Downloading only missing or changed files.
-   Local caching so the knob can start with its last valid
    configuration when offline.
-   Validation before activating new configuration or application code.
-   Retaining the previous working app/configuration if an update fails.
-   Clear diagnostics for missing apps, incompatible versions, provider
    failures, and network errors.

Avoid building a sophisticated package manager prematurely. Start with a
simple manifest and reliable download/update behavior.

Remote Python code is executable code. Application sources and updates
must come from a trusted source. The design should include transport
security, integrity/version validation, and a clear trust model before
deployment beyond a controlled development network.

## 14. User experience

The interface should be driven by the capabilities available in the
active configuration.

Examples:

-   Living room: media, lighting, curtains, TV.
-   Bedroom: media and lighting.
-   Tesla: vehicle controls and weather.

The runtime should not show empty sections for capabilities that are not
configured.

An application may provide its own navigation for multiple capabilities.
For example, `media.py` may provide separate music and TV views or a
unified media screen.

The physical encoder should be the primary interaction method. Touch can
supplement it where useful, but the first milestone should not depend on
a complicated touch UI.

The UI should communicate loading, disconnected, unavailable, and error
states without freezing the whole device.

## 15. Security and operational considerations

-   Do not hardcode Wi-Fi credentials, API tokens, or vehicle
    credentials in public source files.
-   Do not expose provider secrets in logs or screen diagnostics.
-   Validate downloaded configuration before using it.
-   Treat downloaded Python applications as executable trusted code.
-   Prefer HTTPS for remote configuration and application delivery.
-   Consider app/provider permissions so an application only receives
    the services and secrets it needs.
-   Ensure a failed app cannot permanently prevent the runtime from
    booting into a recovery or diagnostic mode.
-   Provide a way to recover configuration and reinstall known-good
    firmware.

## 16. Milestones and acceptance criteria

### Milestone A --- Hardware baseline

**Complete when:**

-   Correct MCU can be flashed repeatably.
-   MicroPython starts.
-   Display controller and initialization are confirmed.
-   A Python script draws colors, text, and shapes on the 360 × 360
    screen.
-   Encoder rotation and button input are read reliably.

### Milestone B --- Minimal runtime

**Complete when:**

-   Runtime starts from boot.
-   Runtime can load a local application.
-   App receives configuration.
-   App can draw through the graphics abstraction.
-   App can handle encoder input.
-   App errors do not make the device unrecoverable.

### Milestone C --- Configuration-driven apps

**Complete when:**

-   Device downloads and validates a room configuration.
-   Runtime determines required apps from capability entries.
-   Multiple capabilities can map to the same app.
-   An app is loaded only once when referenced by multiple capabilities.
-   A room with fewer capabilities exposes fewer app views.

### Milestone D --- Providers and real functionality

**Complete when:**

-   At least one provider works end-to-end.
-   `media.py` can accept two differently configured capabilities, such
    as Music Assistant music and a Home Assistant TV entity.
-   A second provider can be added without rewriting the runtime.
-   Provider failure is reported without crashing unrelated apps.

### Milestone E --- Remote application updates

**Complete when:**

-   Runtime downloads an app not already installed.
-   Runtime updates an app independently of firmware.
-   Failed updates leave a working version available.
-   Configuration can change which apps are loaded without reflashing.

### Milestone F --- Documentation and reproducibility

**Complete when:**

-   A new developer can set up the Raspberry Pi 5 build environment from
    the repository guide.
-   Firmware can be built and flashed using verified instructions.
-   Initial hardware tests and recovery steps are documented.
-   Application authors can write and test a simple app without learning
    the firmware build system.

## 17. Current decisions

  -----------------------------------------------------------------------
  Topic                               Current decision
  ----------------------------------- -----------------------------------
  Device                              Waveshare
                                      ESP32-S3-Knob-Touch-LCD-1.8

  Device-side language                MicroPython

  Product concept                     Generic downloadable Python
                                      application host

  Room/context behavior               Configuration-driven

  Home Assistant                      Optional provider, not a platform
                                      dependency

  Application model                   Independent apps can provide one or
                                      more capabilities

  Example shared app                  `media.py` provides music and TV

  Provider model                      Separate integrations selected
                                      through capability configuration

  Graphics                            LVGL MicroPython remains the
                                      leading candidate, but is not yet
                                      proven on the target

  Application API                     Small project-owned abstraction, to
                                      be defined

  Deployment                          Download configuration and app code
                                      to the device

  Build documentation                 Verified Raspberry Pi 5 workflow
                                      required
  -----------------------------------------------------------------------

## 18. Open questions

These questions should be answered as implementation reaches the
relevant milestone; they should not block the initial display test.

1.  What is the confirmed display controller on the exact board
    revision: ST77916, SH8601, or another compatible implementation?
2.  Which LVGL MicroPython source/branch and build configuration will be
    the maintained firmware baseline?
3.  Is the display driver already functional in the selected build, or
    does it need a board-specific implementation?
4.  What are the verified encoder and button GPIO assignments?
5.  How should room/device identity be provisioned and how does the knob
    obtain its configuration URL?
6.  Where will configuration and app packages be hosted?
7.  What exact schema/versioning rules should configuration and app
    manifests use?
8.  How much application code and state can be kept in RAM, and what
    should be loaded/unloaded on navigation?
9.  Which operations should be asynchronous or scheduled so network
    requests do not block screen interaction?
10. How should provider credentials be provisioned, stored, refreshed,
    and isolated?
11. What is the supported S3XY Commander interface and what Bluetooth
    behavior is possible alongside Wi-Fi?
12. What is the minimum graphics API required by the first real
    applications?
13. Should touch be part of the first usable release or added after
    encoder navigation works?

## 19. Immediate next steps

The next work should be deliberately narrow:

1.  Return to the original `lvgl_micropython` project and the
    development branch already under investigation.
2.  Re-establish a reproducible firmware build and record the exact
    source revision and toolchain.
3.  Resolve the actual display controller and driver path for this
    board.
4.  Get a minimal Python script to draw a solid color, text, a
    rectangle, and a circle.
5.  Read the rotary encoder and button from Python.
6.  Only after those are reliable, implement the configuration loader
    and one minimal application.

Do not start by implementing all the proposed applications, providers,
or a large runtime. First prove the hardware and the simple Python
programming experience that the entire project depends on.

------------------------------------------------------------------------

## Guiding principle

**The knob is a small, configurable computer---not a Home Assistant
accessory.**

Its firmware provides the hardware and runtime foundation. Its
configuration describes what it should do. Downloadable Python
applications provide the experience. Providers connect those
applications to whatever services and devices are available in that
environment.

The user should be able to add a capability, change a room
configuration, or update an application without rebuilding the firmware.

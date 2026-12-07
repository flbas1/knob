# Configuration Manager

## Overview

The Configuration Manager discovers available services, collects their capabilities and entities, and builds the configuration deployed to the knob.

It runs on the development PC, not on the ESP32 knob.

The goal is to make the knob developerless: adding a new application or service provider should not require changes to the Configuration Manager.

The knob is also designed to be portable and self-configuring. Application code, service connectors, and environment-specific configurations can be maintained in Git and downloaded automatically when needed.

## Architecture

The system has three primary components:

### 1. Configuration Manager (`Config.py`)

The central coordinator.

Responsibilities:

- Read `secrets.yml` to identify configured services and credentials.
- Discover and load available service connectors.
- Ask each connector to authenticate and discover its available resources.
- Aggregate discovered applications, entities, and capabilities.
- Display available applications and discovered entities on the PC.
- Allow users to select which applications and entities will be deployed.
- Merge application defaults into `config.yml`, preserving existing user settings.
- Generate the final configuration for the knob.

### 2. Service Connectors

Each service has its own connector responsible for communicating with its backend.

Examples:

- `HAConfig.py` — Home Assistant
- `MAConfig.py` — Music Assistant
- `TuyaConfig.py` — Tuya
- `AppleConfig.py` — Apple
- `CustomConfig.py` — Custom services

Each connector handles its own authentication, API communication, discovery, and translation of backend-specific data.

Connectors report discovered resources and supported capabilities to the Configuration Manager.

The Configuration Manager does not need to understand individual service APIs.

### 3. Applications

Applications define the user experience and interface presented on the knob.

Examples:

- `Lights.py`
- `Weather.py`
- `Climate.py`
- `DoorLocks.py`
- `Music.py`

Each application defines a `baseConfig` dictionary containing its default settings and supported configuration options.

Applications also define the contract that compatible service providers must implement.

For example, `Lights.py` defines the standard operations and state required to control a light. `HALights.py`, `TuyaLights.py`, or `CustomLights.py` implement that contract.

The application controls rendering and interaction. The service connector handles communication.

## Configuration Workflow

1. `Config.py` reads `secrets.yml`.
2. Config discovers configured services and loads their connectors.
3. Each connector authenticates and discovers available resources.
4. Connectors report their discoveries and capabilities to Config.
5. Config presents discovered applications and entities on the PC.
6. The user selects applications and entities for deployment.
7. Config loads the selected applications and merges their `baseConfig` defaults into `config.yml`.
8. Existing user preferences and selections are preserved.
9. The resulting configuration is deployed to the knob.

The PC interface maintains two views:

- **Available:** All discovered applications and entities.
- **Configured:** Applications and entities selected for the knob.

Discovery does not automatically mean deployment.

## Application / Provider Contract

Applications define what functionality is available. Providers implement that functionality.

For example:

| Application | Provider |
|---|---|
| Lights.py | HALights.py |
| Lights.py | TuyaLights.py |
| Lights.py | CustomLights.py |
| Weather.py | NOAAWeather.py |
| Weather.py | OpenWeather.py |
| Climate.py | HAConfig.py |

Providers expose a consistent interface to their application, regardless of their underlying API.

Unsupported capabilities are reported explicitly. For example, a light that does not support RGB color or scenes reports those capabilities as unavailable. The Lights application uses that information to determine which controls to display.

Capabilities and current device state are separate concepts.

## Deployment and Environment Management

The knob is designed to operate independently of the development computer. Application code, service connectors, and configuration profiles are maintained in a Git repository.

Development happens on a computer, such as a Mac. Changes are committed to Git, and the knob checks for updates and downloads the files it needs.

### Automatic Updates

At startup, the knob:

1. Identifies its current environment.
2. Retrieves the applicable deployment manifest.
3. Compares its installed version and file hashes against the repository.
4. Downloads new or modified application and service files.
5. Retrieves the appropriate environment configuration.
6. Validates the downloaded files and configuration.
7. Activates the updated installation.

Updates should use a staging process so the existing working installation remains available until the new version is verified.

If an update fails, the knob should be able to return to its previous working version.

### Environment Profiles

The same knob can operate in different environments, each with its own applications, services, and configuration.

Examples:

- **Home:** Home Assistant, Music Assistant, Tuya, home lighting and climate.
- **Work:** Office services, different lighting and climate controls, work-specific applications.
- **Other:** Additional environments can be created without changing the core application architecture.

When the knob detects a different environment, it retrieves the corresponding profile and downloads the required configuration, applications, and service helpers.

The environment determines what the knob runs, not what the knob is capable of running.

### Repository Organization

A possible repository structure:

```text
knob/
│
├── boot.py
├── main.py
├── manifest.json
│
├── core/
│   ├── environment.py
│   ├── config_loader.py
│   ├── service_manager.py
│   └── app_manager.py
│
├── applications/
│   ├── Lights.py
│   ├── Weather.py
│   ├── Climate.py
│   └── Music.py
│
├── services/
│   ├── HAConfig.py
│   ├── MAConfig.py
│   ├── TuyaConfig.py
│   └── AppleConfig.py
│
└── profiles/
    ├── home/
    │   └── config.yml
    └── work/
        └── config.yml
```

This is a conceptual structure; individual applications and service connectors can be added or removed independently.

### Security

- API credentials and passwords are stored separately from application code.
- Secrets must never be committed to a public Git repository.
- Environment-specific credentials are kept separate.
- The knob receives only the credentials and configuration required for its active environment.
- Deployment files should be verified before activation.

## Secrets and Configuration

### `secrets.yml`

Contains service credentials, API keys, endpoints, and other authentication information.

It also identifies which services are available for discovery.

This file must never be deployed to the knob or committed to source control.

### `config.yml`

Contains the final application configuration deployed to the knob.

It includes application defaults, user preferences, selected providers, entities, and presentation settings.

Application defaults are added when missing but must never overwrite existing user choices.

## Design Principles

- Applications are independent of service providers.
- Service providers are independent of application rendering.
- New applications should not require changes to Config.py.
- New service connectors should not require changes to Config.py.
- Discovery and deployment are separate operations.
- Configuration defaults never overwrite user preferences.
- Authentication credentials remain protected.
- The knob receives only the configuration and resources it needs to run.
- Development and deployment are Git-based.
- Environment changes can trigger automatic configuration and code updates.
- Failed updates should not destroy a working installation.

## Project Goal

Build a modular, extensible application platform for the knob.

The knob should not care whether a light is controlled through Home Assistant, Tuya, Apple, or a custom API. It should not care whether weather comes from NOAA or another provider.

It runs applications. Applications implement consistent contracts. Providers handle the backend details.

The same knob can move between environments and automatically acquire the applications, services, and configuration appropriate to each location.

**One application interface. Multiple interchangeable providers. Multiple environments. A self-configuring knob.**
# Home Connect Local

The **Home Connect Local** allows users to integrate their home appliances supporting the  [Home Connect](https://www.home-connect.com/global) standard for Bosch and Siemens using direct communication over the local network.

## Install the Integration

1. Go to the HACS -> Custom Repositories and add this repository as a Custom Repository [See HACS Documentation for help](https://hacs.xyz/docs/faq/custom_repositories/)

2. Click the button bellow and click 'Download' to install the Integration:

    [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?repository=homeconnect_local_hass&owner=chris-mc1)

3. Restart Home Assistant.

## Prerequisites

To use this integration, you must first create a Home Connect account and connect your appliances.

## Setup

1. Use the [Home Connect Profile Downloader](https://github.com/bruestel/homeconnect-profile-downloader) to download your Appliance profiles, select "openHAB" as target. The downloaded ZIP-file contains each Appliance encryption Key and feature descriptions
2. Click the button below or use "Add Integration" in Home Assistant and select "Home Connect Local".

    [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=homeconnect_ws)

3. Upload the downloaded Profile file.
4. Select the Appliance you want to setup.
5. When the initial connection to the Appliance fails, your asked to manually enter your Appliance IP-Address.
6. Repeat from Step 2 if you want to setup more than one Appliances.

### Configuration parameters

- Profile file: The Profile File you've downloaded with the [Home Connect Profile Downloader](https://github.com/bruestel/homeconnect-profile-downloader)
- Select Appliance: Select the Appliance you want to setup
- Host / IP-Address: Manually enter your Appliance Hostname or IP-Address

## Actions

### `homeconnect_ws.start_program`

Starts a Program on the Appliance.

| Field | Required | Description |
| --- | --- | --- |
| `device_id` | yes | The Appliance to start the Program on |
| `start_in` | no | Delay the Program start |
| `finish_in` | no | Time the Program should be finished in |
| `program` | no | Name of the Program to start, as shown by the *Selected Program* entity. Without this field, the currently selected Program is started |
| `options` | no | Program option values by option name, eg. `Cooking.Common.Option.Hood.VentingLevel: 3` |
| `select_only` | no | Only select the given Program, don't start it. Requires `program` |

A named `program` is started with only the given `options`, the already selected Program is started with its whole option set.

Some Appliances refuse to start certain Programs directly, eg. a Cookit expects `BSH.Common.Program.GuidedProgram` to be selected and the start to be confirmed on the Appliance. For those, set `select_only: true` and start the Program on the Appliance.

```yaml
action: homeconnect_ws.start_program
data:
  device_id: 6c3d4b4e0e0b4c0eb87b0e0e0e0e0e0e
  program: BSH.Common.Program.GuidedProgram
  options:
    BSH.Common.Option.SourceId: 0f1d1043-2086-4696-a654-e1d300b6ad80
  select_only: true
```

### `homeconnect_ws.set_start_in`

Sets the start delay of the selected Program.

| Field | Required | Description |
| --- | --- | --- |
| `device_id` | yes | The Appliance to set the start delay on |
| `start_in` | yes | The start delay |

### `homeconnect_ws.set_finish_in`

Sets the time the selected Program should be finished in.

| Field | Required | Description |
| --- | --- | --- |
| `device_id` | yes | The Appliance to set the finish time on |
| `finish_in` | yes | The time the Program should be finished in |

## Remove integration

This integration follows standard integration removal, no extra steps are required.

## Reporting Issues and Bugs

### Bug report requirements

- A full debug log of at least reloading the config entry and any actions leading to an error
- The [Diagnostics](https://www.home-assistant.io/docs/configuration/troubleshooting/#download-diagnostics) of the Config Entry
- For reports relating to adding a new Appliance: the `*_DeviceDescription.xml` and `*_FeatureMapping.xml` files from the Profile File

### Enabling debug logging

Use one of these two methods enable debug logging:

- Through the UI:
    1. [Enable Debug logging](<https://www.home-assistant.io/docs/configuration/troubleshooting>) on the detail page of the integration
    2. Reload the config entry
    3. Perform the actions that lead to an error
    4. [Disable Debug logging](https://www.home-assistant.io/docs/configuration/troubleshooting/#disable-debug-logging-and-download-logs) on the detail page of the integration

- OR -

- Through configuration.yaml:
    1. Add the following to your [configuration.yaml](https://www.home-assistant.io/docs/configuration/) file:

        ```yaml
        logger:
        logs:
            custom_components.homeconnect_ws: debug # Home Connect Local Integration
            homeconnect_ws: debug
            homeconnect_websocket: debug # Homeconnect websocket Python package
        ```

    2. Restart Home Assistant
    3. Perform the actions that lead to an error
    4. Click the button below or navigate to "Settings" -> "Logs".

        [![Open your Home Assistant instance and show your Home Assistant logs.](https://my.home-assistant.io/badges/logs.svg)](https://my.home-assistant.io/redirect/logs/?)

    5. Download the log file using download button on the left

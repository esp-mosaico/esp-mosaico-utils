# ESP-Mosaico component boundaries

ESP-Mosaico Utils provides reusable device, host and application-integration
components. A consuming workspace owns its applications, board support package
(BSP) pins, `.mosaico.json` and product-specific configuration.

| Owner | Responsibilities | Public entry points |
| --- | --- | --- |
| ESP-Iris | Device protocol and component, host Gateway and Web Workbench | [ESP-Iris overview](../ESP-Iris/README.md), [Component guide](../ESP-Iris/components/esp_iris/README.md), [architecture](../ESP-Iris/docs/esp-iris-architecture.md), [Gateway guide](../ESP-Iris/components/esp_iris/tools/README.md) |
| Mosaico Tools | Workspace CLI, templates, application adapter and Recovery integration | [Tools README](../mosaico-tools/README.md), [Application integration](../mosaico-tools/docs/application-integration.md), [Base firmware recovery](../mosaico-tools/docs/recovery.md), [migration guide](../mosaico-tools/docs/migration-0.2.md) |
| Shared resources | Consumer-independent GSP acquisition and Ideas display-resource generation | [Shared resources](../shared/README.md) |
| Reviewed Recovery bundle | Multi-source published Vibe Mode firmware bundle fetched and cached on demand | [Vibe Mode releases](https://vibe-mode.mosaico.esp-claw.com/), [Base firmware recovery](../mosaico-tools/docs/recovery.md), [Recovery migration](recovery-iris-migration.md), [Recovery API](https://vibe-mode.mosaico.esp-claw.com/api/v1/recovery/stable/manifest.v1) |
| Consuming workspace | Applications, BSP selection and product configuration | [Application integration](../mosaico-tools/docs/application-integration.md) |

Mosaico Tools uses ESP-Iris public host APIs and the public Recovery contract.
Vibe Mode implements that contract; ordinary applications integrate through
the documented adapter and do not own the retained maintenance firmware.

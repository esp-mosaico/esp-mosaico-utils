// SPDX-License-Identifier: Apache-2.0
#pragma once

namespace mosaico_web {
enum class Mode { Auto, LanOnly, HotspotOnly };
enum class Route { Unavailable, Lan, Hotspot };

// Call from the network owner. A lease is necessary, but does not prove the
// phone can reach the device. Only a local action can request a direct retry.
constexpr Route choose_route(Mode mode, bool has_sta_ip, bool direct = false) {
  if (mode == Mode::LanOnly)
    return has_sta_ip && !direct ? Route::Lan : Route::Unavailable;
  if (mode == Mode::HotspotOnly || direct || !has_sta_ip)
    return Route::Hotspot;
  return Route::Lan;
}
}

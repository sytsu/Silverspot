// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): FEX's side of the start's counters (build/silverspot-stats/silverspot_stats.h, roadmap M1). The page is
// the one SILVERSPOT_STATS names, looked up once; with none, every call below does nothing. Copied into FEX by
// tools/patch-fex-ios-stats.py.
#pragma once

#include "Interface/Core/silverspot_stats.h"

#include <cstdlib>

namespace FEXCore::SilverspotStats {
inline silverspot_stats* Page() {
  static silverspot_stats* const P = silverspot_stats_from_env(getenv(SILVERSPOT_STATS_ENV));
  return P;
}

inline void Corrupt(int Tier, int Reason) {
  if (auto* S = Page()) {
    silverspot_stats_add(&S->corrupt[Tier][Reason], 1);
  }
}
} // namespace FEXCore::SilverspotStats

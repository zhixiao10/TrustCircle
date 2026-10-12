import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/trustcircle_repository.dart';
import '../models/family_models.dart';

final familyProvider = FutureProvider<({List<FamilyMember> members, bool demo})>(
    (ref) => ref.watch(repositoryProvider).family());

final metricsProvider = FutureProvider<Metrics24h>((ref) => ref.watch(repositoryProvider).metrics());

final recentSessionsProvider =
    FutureProvider<List<SessionSummary>>((ref) => ref.watch(repositoryProvider).sessions());

/// Re-fetches all Hub data (pull-to-refresh).
void refreshHub(WidgetRef ref) {
  ref.invalidate(familyProvider);
  ref.invalidate(metricsProvider);
  ref.invalidate(recentSessionsProvider);
}

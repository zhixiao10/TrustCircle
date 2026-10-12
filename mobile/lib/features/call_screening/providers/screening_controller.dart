import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/demo_data.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../../core/localization/app_strings.dart';
import '../../../core/notifications/notification_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../family_shield/models/family_models.dart';
import '../../xai_drawer/models/xai_report_model.dart';
import '../service/call_detection_service.dart';

enum ScreeningPhase { incoming, blocked, baiting, summary }

class ChatTurn {
  const ChatTurn(this.text, {required this.fromScammer});
  final Bi text;
  final bool fromScammer;
}

class ScreeningState {
  const ScreeningState({
    this.phase = ScreeningPhase.incoming,
    this.callerRisk = 88,
    this.number = '+886 2 5555 0187',
    this.turns = const [],
    this.intel = const ScambaitIntel(),
    this.sessionCode,
    this.busy = false,
  });

  final ScreeningPhase phase;
  final int callerRisk;
  final String number;
  final List<ChatTurn> turns;
  final ScambaitIntel intel;
  final String? sessionCode;
  final bool busy;

  ScreeningState copyWith({
    ScreeningPhase? phase,
    int? callerRisk,
    String? number,
    List<ChatTurn>? turns,
    ScambaitIntel? intel,
    String? sessionCode,
    bool? busy,
  }) =>
      ScreeningState(
        phase: phase ?? this.phase,
        callerRisk: callerRisk ?? this.callerRisk,
        number: number ?? this.number,
        turns: turns ?? this.turns,
        intel: intel ?? this.intel,
        sessionCode: sessionCode ?? this.sessionCode,
        busy: busy ?? this.busy,
      );
}

/// Screen 3: pre-answer screening and AI scambaiting (stall the scammer, capture intel).
class ScreeningController extends Notifier<ScreeningState> {
  Timer? _timer;
  int _cursor = 0;
  static const _secondsPerTurn = 24;

  static const _numbers = ['+886 2 5555 0187', '+886 4 2222 0933', '+852 5555 0142', '+886 7 3333 0710'];
  static const _risks = [88, 93, 79, 96];
  int _callIdx = 0;

  @override
  ScreeningState build() {
    ref.onDispose(() => _timer?.cancel());
    return ScreeningState(number: _numbers[0], callerRisk: _risks[0]);
  }

  void nextCall() {
    _timer?.cancel();
    _callIdx = (_callIdx + 1) % _numbers.length;
    _cursor = 0;
    state = ScreeningState(number: _numbers[_callIdx], callerRisk: _risks[_callIdx]);
  }

  Future<void> hangUpAndBlock() async {
    state = state.copyWith(phase: ScreeningPhase.blocked);
    await CallDetectionService.endCall();
    await CallDetectionService.blockNumber(state.number);
  }

  Future<void> letAiAnswer() async {
    if (state.phase != ScreeningPhase.incoming) return;
    state = state.copyWith(phase: ScreeningPhase.baiting, busy: true);
    final repo = ref.read(repositoryProvider);
    final started = await repo.scambaitStart(caller: state.number);
    _cursor = 0;
    state = state.copyWith(sessionCode: started.code, busy: false, turns: [ChatTurn(started.opening, fromScammer: false)]);
    _timer = Timer.periodic(const Duration(milliseconds: 3200), (_) => _step());
    _step();
  }

  Future<void> _step() async {
    if (state.phase != ScreeningPhase.baiting || state.busy) return;
    if (_cursor >= DemoData.scammerScript.length) {
      _timer?.cancel();
      await endCall();
      return;
    }
    final line = DemoData.scammerScript[_cursor++];
    state = state.copyWith(busy: true, turns: [...state.turns, ChatTurn(line, fromScammer: true)]);
    final r = await ref.read(repositoryProvider).scambaitTurn(state.sessionCode!, line.zh, _secondsPerTurn, state.intel);
    if (!ref.mounted || state.phase != ScreeningPhase.baiting) return;
    state = state.copyWith(busy: false, intel: r.intel, turns: [...state.turns, ChatTurn(r.reply, fromScammer: false)]);
  }

  Future<void> endCall() async {
    _timer?.cancel();
    if (state.phase != ScreeningPhase.baiting) return;
    state = state.copyWith(phase: ScreeningPhase.summary, busy: false);
    final locale = ref.read(localeProvider);
    final s = S(locale);
    ref.read(notificationServiceProvider).show(
          s.t('screen.push.title'),
          s.t('screen.push.body', {'sec': '${state.intel.stalledSeconds}'}),
          color: TC.cyan,
        );
  }

  Future<void> reportTo165() async {
    final code = state.sessionCode;
    if (code != null) await ref.read(repositoryProvider).report165(code);
    state = state.copyWith(intel: state.intel.copyWith(reported: true));
  }
}

final screeningProvider = NotifierProvider<ScreeningController, ScreeningState>(ScreeningController.new);

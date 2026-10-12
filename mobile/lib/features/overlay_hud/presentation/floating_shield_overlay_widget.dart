import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_overlay_window/flutter_overlay_window.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../call_screening/service/call_detection_service.dart';

/// Presentational HUD shown when risk >= 60. Shared by the system overlay (Android)
/// and the in-app dialer simulation.
class FloatingShieldHud extends StatelessWidget {
  const FloatingShieldHud({
    super.key,
    required this.score,
    required this.reasonZh,
    required this.reasonEn,
    required this.locale,
    required this.onHangUp,
    required this.onCall165,
    this.onEvidence,
  });

  final double score;
  final String reasonZh;
  final String reasonEn;
  final AppLocale locale;
  final VoidCallback onHangUp;
  final VoidCallback onCall165;
  final VoidCallback? onEvidence;

  @override
  Widget build(BuildContext context) {
    final s = S(locale);
    return Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(28),
        gradient: const LinearGradient(
          colors: [Color(0xFF2A0A14), Color(0xFF14070E)],
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
        ),
        border: Border.all(color: TC.danger.withValues(alpha: 0.7), width: 1.4),
        boxShadow: [BoxShadow(color: TC.danger.withValues(alpha: 0.45), blurRadius: 40, spreadRadius: -6)],
      ),
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Center(
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
              decoration: BoxDecoration(
                color: TC.danger.withValues(alpha: 0.18),
                borderRadius: BorderRadius.circular(99),
                border: Border.all(color: TC.danger.withValues(alpha: 0.6)),
              ),
              child: Text('[ ${s.t('overlay.badge')} ]',
                  style: const TextStyle(color: Color(0xFFFF8A9E), fontWeight: FontWeight.w700, fontSize: 12.5)),
            ),
          ),
          const SizedBox(height: 14),
          Row(children: [
            _ScoreRing(score: score),
            const SizedBox(width: 16),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s.t('overlay.title'),
                    style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800, height: 1.15, color: Colors.white)),
                const SizedBox(height: 6),
                Text('${s.t('risk.score')} ${score.round()}/100 · ${s.t('risk.danger')}',
                    style: const TextStyle(color: Color(0xFFFF8A9E), fontSize: 13, fontWeight: FontWeight.w600)),
              ]),
            ),
          ]),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.05),
              borderRadius: BorderRadius.circular(16),
              border: Border(left: BorderSide(color: TC.danger, width: 3)),
            ),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(s.t('overlay.flag'),
                  style: const TextStyle(color: TC.textLow, fontSize: 11, letterSpacing: 0.6, fontWeight: FontWeight.w600)),
              const SizedBox(height: 6),
              Text('"$reasonZh"',
                  style: const TextStyle(fontSize: 15.5, height: 1.35, fontStyle: FontStyle.italic, color: Colors.white)),
              if (reasonEn.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(reasonEn, style: const TextStyle(fontSize: 12.5, color: TC.textMid, height: 1.3)),
              ],
            ]),
          ),
          const SizedBox(height: 16),
          _GlowButton(label: s.t('overlay.hangup'), onTap: onHangUp),
          const SizedBox(height: 10),
          OutlinedButton(
            onPressed: onCall165,
            style: OutlinedButton.styleFrom(
              foregroundColor: Colors.white,
              side: BorderSide(color: Colors.white.withValues(alpha: 0.35)),
              padding: const EdgeInsets.symmetric(vertical: 14),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            ),
            child: Text('[ ${s.t('overlay.call165')} ]', style: const TextStyle(fontWeight: FontWeight.w700)),
          ),
          if (onEvidence != null)
            TextButton(
              onPressed: onEvidence,
              child: Text(s.t('overlay.evidence'), style: const TextStyle(color: TC.cyan, fontWeight: FontWeight.w600)),
            ),
        ],
      ),
    );
  }
}

class _GlowButton extends StatefulWidget {
  const _GlowButton({required this.label, required this.onTap});
  final String label;
  final VoidCallback onTap;
  @override
  State<_GlowButton> createState() => _GlowButtonState();
}

class _GlowButtonState extends State<_GlowButton> with SingleTickerProviderStateMixin {
  late final AnimationController _c =
      AnimationController(vsync: this, duration: const Duration(milliseconds: 1100))..repeat(reverse: true);

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _c,
      builder: (_, child) => Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(18),
          boxShadow: [BoxShadow(color: TC.danger.withValues(alpha: 0.35 + _c.value * 0.4), blurRadius: 18 + _c.value * 14)],
        ),
        child: child,
      ),
      child: SizedBox(
        width: double.infinity,
        child: FilledButton(
          key: const Key('hud_hangup_button'),
          onPressed: widget.onTap,
          style: FilledButton.styleFrom(
            backgroundColor: TC.danger,
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(vertical: 18),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
          ),
          child: Text(widget.label, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
        ),
      ),
    );
  }
}

class _ScoreRing extends StatelessWidget {
  const _ScoreRing({required this.score});
  final double score;
  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 74,
      height: 74,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: score / 100),
        duration: const Duration(milliseconds: 700),
        curve: Curves.easeOutCubic,
        builder: (_, v, __) => CustomPaint(
          painter: _RingPainter(v, TC.danger),
          child: Center(
            child: Text('${(v * 100).round()}',
                style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: Colors.white)),
          ),
        ),
      ),
    );
  }
}

class _RingPainter extends CustomPainter {
  _RingPainter(this.v, this.color);
  final double v;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final track = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 7
      ..color = Colors.white.withValues(alpha: 0.1);
    canvas.drawArc(rect.deflate(5), 0, math.pi * 2, false, track);
    final p = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 7
      ..shader = SweepGradient(
        startAngle: -math.pi / 2,
        endAngle: math.pi * 1.5,
        colors: [color.withValues(alpha: 0.6), color],
        transform: const GradientRotation(-math.pi / 2),
      ).createShader(rect);
    canvas.drawArc(rect.deflate(5), -math.pi / 2, math.pi * 2 * v, false, p);
  }

  @override
  bool shouldRepaint(_RingPainter old) => old.v != v;
}

Future<void> launch165() async {
  try {
    await launchUrl(Uri(scheme: 'tel', path: '165'));
  } catch (_) {}
}

/// Entry widget of the Android system-overlay isolate (`overlayMain`). It receives risk
/// data from the main isolate through `FlutterOverlayWindow.overlayListener`.
class FloatingShieldOverlayWidget extends StatefulWidget {
  const FloatingShieldOverlayWidget({super.key});
  @override
  State<FloatingShieldOverlayWidget> createState() => _FloatingShieldOverlayWidgetState();
}

class _FloatingShieldOverlayWidgetState extends State<FloatingShieldOverlayWidget> {
  StreamSubscription? _sub;
  double _score = 0;
  String _zh = '對方要求轉帳至監管帳戶，此為 100% 詐騙話術';
  String _en = '';
  AppLocale _locale = AppLocale.zhTW;

  @override
  void initState() {
    super.initState();
    _sub = FlutterOverlayWindow.overlayListener.listen((data) {
      if (data is Map && mounted) {
        setState(() {
          _score = (data['risk_score'] as num?)?.toDouble() ?? _score;
          _zh = (data['reason_zh'] ?? _zh).toString();
          _en = (data['reason_en'] ?? _en).toString();
          _locale = AppLocale.fromCode(data['locale']?.toString());
        });
      }
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: AppTheme.dark(useGoogleFonts: false),
      home: Scaffold(
        backgroundColor: Colors.transparent,
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: FloatingShieldHud(
              score: _score <= 0 ? 90 : _score,
              reasonZh: _zh,
              reasonEn: _en,
              locale: _locale,
              onHangUp: () async {
                await CallDetectionService.endCall();
                await FlutterOverlayWindow.closeOverlay();
              },
              onCall165: () async {
                await launch165();
              },
            ),
          ),
        ),
      ),
    );
  }
}

import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Semicircular risk gauge (0-100) with threshold ticks at 30 and 60.
class RiskGauge extends StatelessWidget {
  const RiskGauge({super.key, required this.score, this.size = 220, required this.label});
  final double score;
  final double size;
  final String label;

  @override
  Widget build(BuildContext context) {
    final color = TC.riskColor(score);
    return SizedBox(
      width: size,
      height: size * 0.62,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: score),
        duration: const Duration(milliseconds: 650),
        curve: Curves.easeOutCubic,
        builder: (_, v, __) => CustomPaint(
          painter: _GaugePainter(v),
          child: Align(
            alignment: const Alignment(0, 0.55),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text(v.round().toString(),
                  style: TextStyle(fontSize: size * 0.24, fontWeight: FontWeight.w800, color: color, height: 1)),
              const SizedBox(height: 2),
              Text(label, style: TextStyle(fontSize: size * 0.06, color: TC.textMid, fontWeight: FontWeight.w600)),
            ]),
          ),
        ),
      ),
    );
  }
}

class _GaugePainter extends CustomPainter {
  _GaugePainter(this.v);
  final double v;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final stroke = w * 0.075;
    final rect = Rect.fromCircle(center: Offset(w / 2, w / 2), radius: w / 2 - stroke);
    const start = math.pi;
    const sweep = math.pi;

    // Zone track
    void zone(double from, double to, Color c) {
      canvas.drawArc(
          rect,
          start + sweep * from / 100,
          sweep * (to - from) / 100 - 0.015,
          false,
          Paint()
            ..style = PaintingStyle.stroke
            ..strokeWidth = stroke
            ..strokeCap = StrokeCap.butt
            ..color = c.withValues(alpha: 0.18));
    }

    zone(0, 30, TC.safe);
    zone(30, 60, TC.warning);
    zone(60, 100, TC.danger);

    // Value arc
    final color = TC.riskColor(v);
    canvas.drawArc(
      rect,
      start,
      sweep * (v.clamp(0, 100)) / 100,
      false,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke
        ..strokeCap = StrokeCap.round
        ..color = color
        ..maskFilter = const MaskFilter.blur(BlurStyle.solid, 0.5),
    );
    // Glow
    canvas.drawArc(
      rect,
      start,
      sweep * (v.clamp(0, 100)) / 100,
      false,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke * 1.9
        ..strokeCap = StrokeCap.round
        ..color = color.withValues(alpha: 0.22)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 10),
    );

    // Needle dot
    final a = start + sweep * v.clamp(0, 100) / 100;
    final r = rect.width / 2;
    final dot = Offset(rect.center.dx + r * math.cos(a), rect.center.dy + r * math.sin(a));
    canvas.drawCircle(dot, stroke * 0.55, Paint()..color = Colors.white);

    // Threshold ticks
    for (final t in [30.0, 60.0]) {
      final ang = start + sweep * t / 100;
      final p1 = Offset(rect.center.dx + (r - stroke * 0.9) * math.cos(ang), rect.center.dy + (r - stroke * 0.9) * math.sin(ang));
      final p2 = Offset(rect.center.dx + (r + stroke * 0.9) * math.cos(ang), rect.center.dy + (r + stroke * 0.9) * math.sin(ang));
      canvas.drawLine(p1, p2, Paint()..color = Colors.white38..strokeWidth = 1.4);
    }
  }

  @override
  bool shouldRepaint(_GaugePainter old) => old.v != v;
}

/// Tiny bar sparkline for the risk history.
class RiskSparkline extends StatelessWidget {
  const RiskSparkline({super.key, required this.values, this.height = 36});
  final List<double> values;
  final double height;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: height,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          for (final v in values)
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2),
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 400),
                  height: (v / 100 * height).clamp(4, height),
                  decoration: BoxDecoration(
                    color: TC.riskColor(v),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

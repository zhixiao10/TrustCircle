import 'package:flutter/foundation.dart';

enum RiskLevel { safe, suspicious, danger }

/// UI score thresholds (spec Section II).
class RiskThresholds {
  RiskThresholds._();
  static const double suspicious = 30;
  static const double danger = 60;

  /// V55 / V61.6 sigmoid-output thresholds corresponding to the UI thresholds.
  static const double logitSuspicious = 0.28;
  static const double logitDanger = 0.50;

  static RiskLevel levelFor(double score) => score >= danger
      ? RiskLevel.danger
      : (score >= suspicious ? RiskLevel.suspicious : RiskLevel.safe);

  static String dispositionFor(double score) => score >= danger
      ? 'COMPLIED'
      : (score >= suspicious ? 'PARTIAL' : 'REJECTED');

  /// Piecewise-linear mapping of a model probability to the 0-100 UI scale such that
  /// 0.28 -> 30 and 0.50 -> 60 (keeps UI bands aligned with V55/V61.6 operating points).
  static double scoreFromProbability(double p) {
    p = p.clamp(0.0, 1.0);
    if (p < logitSuspicious) return p / logitSuspicious * 29.9;
    if (p < logitDanger) return 30 + (p - logitSuspicious) / (logitDanger - logitSuspicious) * 29.9;
    return 60 + (p - logitDanger) / (1 - logitDanger) * 40;
  }

  static double probabilityFromScore(double s) {
    s = s.clamp(0.0, 100.0);
    if (s < suspicious) return s / 29.9 * logitSuspicious;
    if (s < danger) return logitSuspicious + (s - 30) / 29.9 * (logitDanger - logitSuspicious);
    return logitDanger + (s - 60) / 40 * (1 - logitDanger);
  }
}

@immutable
class TermMatch {
  const TermMatch({
    required this.category,
    required this.term,
    required this.weight,
    required this.glossEn,
    required this.glossZh,
  });
  final String category; // CLCA | FFLA | SEBA
  final String term;
  final int weight;
  final String glossEn;
  final String glossZh;
}

@immutable
class DetectionResult {
  const DetectionResult({
    required this.score,
    required this.matches,
    required this.snippetZh,
    required this.snippetEn,
    required this.reasonZh,
    required this.reasonEn,
    required this.latencyMs,
    this.engine = 'V61.6-Ordinal31-INT8 (ONNX)',
    this.pPartialOrComplied,
    this.pComplied,
  });

  final double score;
  final List<TermMatch> matches;
  final String snippetZh;
  final String snippetEn;
  final String reasonZh;
  final String reasonEn;
  final double latencyMs;
  final String engine;

  /// V61.6 Ordinal threshold 0: P(Y > 0) = P(PARTIAL or COMPLIED)
  final double? pPartialOrComplied;

  /// V61.6 Ordinal threshold 1: P(Y > 1) = P(COMPLIED)
  final double? pComplied;

  RiskLevel get level => RiskThresholds.levelFor(score);
  String get disposition => RiskThresholds.dispositionFor(score);
  bool get isDanger => level == RiskLevel.danger;
  bool get isSuspicious => level == RiskLevel.suspicious;
  double get probability => RiskThresholds.probabilityFromScore(score);

  List<String> termsOf(String category) =>
      matches.where((m) => m.category == category).map((m) => m.term).toList();

  static const empty = DetectionResult(
    score: 0,
    matches: [],
    snippetZh: '未偵測到詐騙特徵',
    snippetEn: 'No scam indicators detected',
    reasonZh: '未偵測到詐騙特徵',
    reasonEn: 'No scam indicators.',
    latencyMs: 0,
  );
}

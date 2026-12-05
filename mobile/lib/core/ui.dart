import 'package:flutter/material.dart';

import 'theme.dart';

/// Page container matching the prototype `.wrap`:
/// fluid width, padding 16/24/28 (14 on narrow screens).
class ProtoWrap extends StatelessWidget {
  const ProtoWrap({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.of(context).size.width >= 820;
    return Padding(
      padding: wide
          ? const EdgeInsets.fromLTRB(24, 16, 24, 28)
          : const EdgeInsets.all(14),
      child: child,
    );
  }
}

/// Prototype `.lab` — small uppercase section label.
class ProtoLabel extends StatelessWidget {
  const ProtoLabel(this.text, {super.key});
  final String text;

  @override
  Widget build(BuildContext context) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(
        fontSize: 11,
        fontWeight: FontWeight.w800,
        letterSpacing: 1.5,
        color: AppColors.muted,
      ),
    );
  }
}

/// Prototype `.card` — surface1, 16px radius, 1.5px border, 16/20 padding.
class ProtoCard extends StatelessWidget {
  const ProtoCard({super.key, required this.child, this.padding});
  final Widget child;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: AppColors.surface1,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border, width: 1.5),
      ),
      padding: padding ?? const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
      child: child,
    );
  }
}

/// Prototype `.btn` / `.btn.p` — tinted accent button, or solid accent
/// with dark text for the primary action.
class ProtoButton extends StatelessWidget {
  const ProtoButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.primary = false,
    this.busy = false,
    this.accent,
    this.expand = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool primary;
  final bool busy;
  final Color? accent;
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final c = accent ?? AppColors.run;
    final enabled = onPressed != null && !busy;
    // Busy buttons stay full-strength so the spinner + label stay visible.
    final fg = (enabled || busy)
        ? (primary ? AppColors.bg : c)
        : c.withValues(alpha: 0.4);
    final child = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (busy) ...[
          SizedBox(
            width: 16,
            height: 16,
            child: CircularProgressIndicator(strokeWidth: 2, color: fg),
          ),
          const SizedBox(width: 10),
        ],
        Flexible(child: Text(label)),
      ],
    );

    Widget btn = InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: enabled ? onPressed : null,
      child: Container(
        constraints: const BoxConstraints(minHeight: 42),
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
        decoration: BoxDecoration(
          color: primary ? c : c.withValues(alpha: 0.18),
          border: Border.all(color: c, width: 1.5),
          borderRadius: BorderRadius.circular(12),
        ),
        child: DefaultTextStyle(
          style: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w800,
            color: fg,
          ),
          child: IconTheme(
            data: IconThemeData(color: fg, size: 18),
            child: child,
          ),
        ),
      ),
    );
    if (expand) btn = SizedBox(width: double.infinity, child: btn);
    return btn;
  }
}

/// Prototype `.chip` — pill with accent border + text.
class ProtoChip extends StatelessWidget {
  const ProtoChip(this.text, {super.key, this.accent});
  final String text;
  final Color? accent;

  @override
  Widget build(BuildContext context) {
    final c = accent ?? AppColors.run;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
      decoration: BoxDecoration(
        border: Border.all(color: c, width: 1.5),
        borderRadius: BorderRadius.circular(99),
      ),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w700,
          color: c,
        ),
      ),
    );
  }
}

/// Prototype `.tg` — small weekday/activity toggle.
class ProtoToggle extends StatelessWidget {
  const ProtoToggle({
    super.key,
    required this.label,
    required this.selected,
    required this.onTap,
    this.accent,
    this.enabled = true,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;
  final Color? accent;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final c = accent ?? AppColors.run;
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: enabled ? onTap : null,
      child: Container(
        constraints: const BoxConstraints(minHeight: 34),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: selected ? c.withValues(alpha: 0.10) : Colors.transparent,
          border: Border.all(
            color: selected ? c : AppColors.border,
            width: 1.5,
          ),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            color: enabled
                ? (selected ? c : AppColors.muted)
                : AppColors.muted.withValues(alpha: 0.4),
          ),
        ),
      ),
    );
  }
}

/// Prototype `.banner` — dashed accent border notice strip.
class ProtoBanner extends StatelessWidget {
  const ProtoBanner({
    super.key,
    required this.message,
    required this.buttonLabel,
    required this.onAction,
    this.accent,
  });

  final String message;
  final String buttonLabel;
  final VoidCallback onAction;
  final Color? accent;

  @override
  Widget build(BuildContext context) {
    final c = accent ?? AppColors.notice;
    return CustomPaint(
      painter: _DashedRRectPainter(color: c),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        decoration: BoxDecoration(
          color: AppColors.surface1,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          children: [
            Expanded(
              child: Text(
                message,
                style: const TextStyle(fontSize: 14, height: 1.4),
              ),
            ),
            const SizedBox(width: 16),
            ProtoButton(
              label: buttonLabel,
              primary: true,
              accent: c,
              onPressed: onAction,
            ),
          ],
        ),
      ),
    );
  }
}

class _DashedRRectPainter extends CustomPainter {
  _DashedRRectPainter({required this.color});
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    final rrect = RRect.fromRectAndRadius(
      Offset.zero & size,
      const Radius.circular(14),
    );
    const dash = 6.0;
    const gap = 4.0;
    final path = Path()..addRRect(rrect);
    for (final metric in path.computeMetrics()) {
      var dist = 0.0;
      while (dist < metric.length) {
        final next = (dist + dash).clamp(0.0, metric.length);
        canvas.drawPath(metric.extractPath(dist, next), paint);
        dist = next + gap;
      }
    }
  }

  @override
  bool shouldRepaint(_DashedRRectPainter old) => old.color != color;
}

/// Prototype `.toast` — bottom-center pill notification.
void showProtoToast(BuildContext context, String message) {
  final overlay = Overlay.of(context);
  late OverlayEntry entry;
  entry = OverlayEntry(
    builder: (ctx) => Positioned(
      bottom: 24,
      left: 0,
      right: 0,
      child: Center(
        child: Material(
          color: Colors.transparent,
          child: Container(
            padding:
                const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
            decoration: BoxDecoration(
              color: AppColors.surface2,
              border: Border.all(color: AppColors.run, width: 1.5),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              message,
              style: const TextStyle(
                fontWeight: FontWeight.w600,
                fontSize: 14,
                color: AppColors.text,
              ),
            ),
          ),
        ),
      ),
    ),
  );
  overlay.insert(entry);
  Future.delayed(const Duration(milliseconds: 2200), () {
    if (entry.mounted) entry.remove();
  });
}

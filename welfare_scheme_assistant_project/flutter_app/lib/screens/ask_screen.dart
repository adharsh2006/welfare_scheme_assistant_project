import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/scheme_models.dart';
import '../services/api_service.dart';

class AskScreen extends StatefulWidget {
  final String language;
  final ValueChanged<String> onLanguageChanged;

  const AskScreen({
    super.key,
    required this.language,
    required this.onLanguageChanged,
  });

  @override
  State<AskScreen> createState() => _AskScreenState();
}

class _AskScreenState extends State<AskScreen> {
  final ApiService _api = ApiService();
  final TextEditingController _controller = TextEditingController();
  String? _classFilter;
  bool _loading = false;
  AskResponse? _response;
  String? _error;

  Future<void> _submit() async {
    final q = _controller.text.trim();
    if (q.isEmpty) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await _api.askQuestion(
        query: q,
        targetLanguage: widget.language,
        classificationFilter: _classFilter,
      );
      if (mounted) setState(() => _response = res);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Color _decisionColor(String d, ColorScheme cs) {
    if (d == 'ACCEPT') return Colors.green.shade700;
    if (d == 'REPAIR') return Colors.orange.shade800;
    return cs.error;
  }

  @override
  Widget build(BuildContext context) {
    final isTa = widget.language == 'ta';
    final cs = Theme.of(context).colorScheme;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: DropdownButtonFormField<String?>(
                value: _classFilter,
                decoration: const InputDecoration(
                  labelText: 'Scheme Scope',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: const [
                  DropdownMenuItem(value: null, child: Text('All (Central First)')),
                  DropdownMenuItem(value: 'Central', child: Text('Central Govt Only')),
                  DropdownMenuItem(value: 'State', child: Text('Tamil Nadu Only')),
                ],
                onChanged: (v) => setState(() => _classFilter = v),
              ),
            ),
            const SizedBox(width: 12),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'en', label: Text('EN')),
                ButtonSegment(value: 'ta', label: Text('தமிழ்')),
              ],
              selected: {widget.language},
              onSelectionChanged: (s) => widget.onLanguageChanged(s.first),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _controller,
          maxLines: 3,
          decoration: InputDecoration(
            labelText: isTa
                ? 'திட்டம் பற்றி கேளுங்கள் (தமிழ் / English)'
                : 'Ask about any welfare scheme (English or Tamil)',
            hintText: isTa
                ? 'எ.கா: PM-KISAN திட்டத்தில் எவ்வளவு உதவி கிடைக்கும்?'
                : 'e.g. What is PM-KISAN and who is eligible?',
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: _loading ? null : _submit,
                icon: _loading
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.send),
                label: Text(isTa ? 'பதில் பெறுக' : 'Ask & Verify'),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.outlined(
              tooltip: 'Voice Input (Whisper STT when enabled on server)',
              onPressed: () {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text(
                        'Voice input uses /speech/stt (Whisper). Text input is active.'),
                  ),
                );
              },
              icon: const Icon(Icons.mic),
            ),
          ],
        ),
        if (_error != null) ...[
          const SizedBox(height: 12),
          Text(_error!, style: TextStyle(color: cs.error)),
        ],
        if (_response != null) ...[
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Chip(
                        backgroundColor:
                            _decisionColor(_response!.decision, cs).withOpacity(0.15),
                        label: Text(
                          'Verification: ${_response!.decision}',
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: _decisionColor(_response!.decision, cs),
                          ),
                        ),
                      ),
                      const Spacer(),
                      Text(
                        '${_response!.totalLatencyMs.toStringAsFixed(0)} ms',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (isTa && _response!.answerTa != null) ...[
                    Text(
                      _response!.answerTa!,
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    const Divider(height: 24),
                    Text('English Reference:',
                        style: Theme.of(context).textTheme.labelMedium),
                    const SizedBox(height: 4),
                  ],
                  Text(
                    _response!.answerEn,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ],
              ),
            ),
          ),
          if (_response!.sources.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Official Sources',
                style: Theme.of(context).textTheme.titleMedium),
            ..._response!.sources.map(
              (src) => Card(
                child: ListTile(
                  title: Text('[${src['slot']}] ${src['scheme_name']}'),
                  subtitle: Text(
                      '${src['classification']} • ${src['ministry']}\nLast Verified: ${src['last_verified_date']}'),
                  trailing: IconButton(
                    icon: const Icon(Icons.open_in_new),
                    onPressed: () {
                      final u = Uri.tryParse(src['official_source_url'] ?? '');
                      if (u != null) launchUrl(u);
                    },
                  ),
                ),
              ),
            ),
          ],
          if (_response!.claims.isNotEmpty) ...[
            const SizedBox(height: 12),
            ExpansionTile(
              title: Text(
                  'Claim-Level Verification (${_response!.claims.length} claims)'),
              children: _response!.claims
                  .map(
                    (c) => ListTile(
                      dense: true,
                      leading: Icon(
                        c.nliLabel == 'Entailment'
                            ? Icons.check_circle
                            : c.nliLabel == 'Contradiction'
                                ? Icons.cancel
                                : Icons.help_outline,
                        color: c.nliLabel == 'Entailment'
                            ? Colors.green
                            : c.nliLabel == 'Contradiction'
                                ? Colors.red
                                : Colors.orange,
                      ),
                      title: Text(c.text),
                      subtitle: Text(
                          'Risk: ${c.riskType} • NLI: ${c.nliLabel} (${c.entailmentScore.toStringAsFixed(2)})'),
                    ),
                  )
                  .toList(),
            ),
          ],
        ],
      ],
    );
  }
}

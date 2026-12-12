import 'package:flutter/material.dart';
import '../services/api_service.dart';

class HomeScreen extends StatefulWidget {
  final String language;
  final ValueChanged<String> onLanguageChanged;
  final VoidCallback onGoToAsk;
  final VoidCallback onGoToDiscover;
  final ValueChanged<String> onExploreFiltered;

  const HomeScreen({
    super.key,
    required this.language,
    required this.onLanguageChanged,
    required this.onGoToAsk,
    required this.onGoToDiscover,
    required this.onExploreFiltered,
  });

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final ApiService _api = ApiService();
  Map<String, dynamic>? _stats;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadStats();
  }

  Future<void> _loadStats() async {
    try {
      final s = await _api.getStats();
      if (mounted) setState(() => _stats = s);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final isTa = widget.language == 'ta';
    final cs = Theme.of(context).colorScheme;

    return RefreshIndicator(
      onRefresh: _loadStats,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Card(
            color: cs.primaryContainer,
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          isTa
                              ? 'அரசு நலத்திட்ட உதவியாளர்'
                              : 'Welfare Scheme Assistant',
                          style: Theme.of(context)
                              .textTheme
                              .headlineSmall
                              ?.copyWith(fontWeight: FontWeight.bold),
                        ),
                      ),
                      SegmentedButton<String>(
                        segments: const [
                          ButtonSegment(value: 'en', label: Text('EN')),
                          ButtonSegment(value: 'ta', label: Text('தமிழ்')),
                        ],
                        selected: {widget.language},
                        onSelectionChanged: (s) =>
                            widget.onLanguageChanged(s.first),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    isTa
                        ? 'மத்திய அரசு மற்றும் தமிழ்நாடு அரசு நலத்திட்டங்களை அதிகாரப்பூர்வ ஆதாரங்களுடன் சரிபார்த்து கண்டறியுங்கள்.'
                        : 'Hallucination-aware bilingual discovery & claim-verified guidance for Central & Tamil Nadu Government welfare schemes.',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 16),
                  Wrap(
                    spacing: 12,
                    runSpacing: 8,
                    children: [
                      FilledButton.icon(
                        onPressed: widget.onGoToDiscover,
                        icon: const Icon(Icons.explore),
                        label: Text(isTa
                            ? 'தகுதியான திட்டங்களைக் கண்டறி'
                            : 'Discover Eligible Schemes'),
                      ),
                      OutlinedButton.icon(
                        onPressed: widget.onGoToAsk,
                        icon: const Icon(Icons.question_answer),
                        label: Text(isTa
                            ? 'கேள்வி கேளுங்கள்'
                            : 'Ask a Scheme Question'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          Text(
            isTa ? 'திட்ட வகைகள்' : 'Quick Filters',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: [
              ActionChip(
                avatar: const Icon(Icons.account_balance, size: 18),
                label: Text(isTa
                    ? 'மத்திய அரசு திட்டங்கள் (முதன்மை)'
                    : 'Central Government Schemes (Priority)'),
                onPressed: () => widget.onExploreFiltered('Central'),
              ),
              ActionChip(
                avatar: const Icon(Icons.location_city, size: 18),
                label: Text(isTa
                    ? 'தமிழ்நாடு அரசு திட்டங்கள்'
                    : 'Tamil Nadu Government Schemes'),
                onPressed: () => widget.onExploreFiltered('State'),
              ),
            ],
          ),
          const SizedBox(height: 20),
          if (_stats != null)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isTa
                          ? 'சரிபார்க்கப்பட்ட அறிவுத் தளம்'
                          : 'Verified Knowledge Base',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 16,
                      runSpacing: 8,
                      children: [
                        _StatChip(
                          label: 'Validated Schemes',
                          value: '${_stats!['total_schemes']}',
                        ),
                        _StatChip(
                          label: 'Central Govt',
                          value: '${_stats!['central_schemes']}',
                        ),
                        _StatChip(
                          label: 'Tamil Nadu',
                          value: '${_stats!['state_schemes']}',
                        ),
                        _StatChip(
                          label: 'Indexed Chunks',
                          value: '${_stats!['total_indexed_chunks']}',
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Last Verified: ${_stats!['last_updated']}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
            )
          else if (_error != null)
            Card(
              color: cs.errorContainer,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text(
                  'Backend unreachable (${_error!}). Configure API URL in Admin tab.',
                ),
              ),
            )
          else
            const Center(child: CircularProgressIndicator()),
        ],
      ),
    );
  }
}

class _StatChip extends StatelessWidget {
  final String label;
  final String value;
  const _StatChip({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(value,
            style: Theme.of(context)
                .textTheme
                .titleLarge
                ?.copyWith(fontWeight: FontWeight.bold)),
        Text(label, style: Theme.of(context).textTheme.bodySmall),
      ],
    );
  }
}

import 'package:flutter/material.dart';
import '../models/scheme_models.dart';
import '../services/api_service.dart';
import 'scheme_detail_screen.dart';

class ExplorerScreen extends StatefulWidget {
  final String initialClassification;
  const ExplorerScreen({super.key, this.initialClassification = 'All'});

  @override
  State<ExplorerScreen> createState() => _ExplorerScreenState();
}

class _ExplorerScreenState extends State<ExplorerScreen> {
  final ApiService _api = ApiService();
  final TextEditingController _searchCtrl = TextEditingController();
  late String _classification;
  List<SchemeRecord> _schemes = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _classification = widget.initialClassification;
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await _api.listSchemes(
        classification: _classification,
        search: _searchCtrl.text.trim(),
      );
      if (mounted) setState(() => _schemes = list);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _searchCtrl,
                  decoration: InputDecoration(
                    hintText: 'Search schemes, categories, beneficiaries...',
                    prefixIcon: const Icon(Icons.search),
                    border: const OutlineInputBorder(),
                    isDense: true,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.clear),
                      onPressed: () {
                        _searchCtrl.clear();
                        _load();
                      },
                    ),
                  ),
                  onSubmitted: (_) => _load(),
                ),
              ),
              const SizedBox(width: 8),
              DropdownButton<String>(
                value: _classification,
                items: const [
                  DropdownMenuItem(value: 'All', child: Text('All')),
                  DropdownMenuItem(value: 'Central', child: Text('Central')),
                  DropdownMenuItem(value: 'State', child: Text('Tamil Nadu')),
                ],
                onChanged: (v) {
                  setState(() => _classification = v ?? 'All');
                  _load();
                },
              ),
            ],
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _error != null
                  ? Center(child: Text(_error!))
                  : ListView.builder(
                      padding: const EdgeInsets.symmetric(horizontal: 16),
                      itemCount: _schemes.length,
                      itemBuilder: (ctx, idx) {
                        final s = _schemes[idx];
                        return Card(
                          child: ListTile(
                            title: Text(s.schemeName,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w600)),
                            subtitle: Text(
                                '${s.classification == 'Central' ? 'Central Govt' : 'Tamil Nadu'} • ${s.ministryOrDepartment}\n${s.schemeCategory}'),
                            isThreeLine: true,
                            trailing: const Icon(Icons.chevron_right),
                            onTap: () => Navigator.of(context).push(
                              MaterialPageRoute(
                                builder: (_) => SchemeDetailScreen(scheme: s),
                              ),
                            ),
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }
}

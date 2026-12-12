import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';

class AdminScreen extends StatefulWidget {
  const AdminScreen({super.key});

  @override
  State<AdminScreen> createState() => _AdminScreenState();
}

class _AdminScreenState extends State<AdminScreen> {
  final ApiService _api = ApiService();
  final _urlCtrl = TextEditingController(text: ApiConfig.baseUrl);
  final _schemeNameCtrl = TextEditingController();
  String _pdfClass = 'Central';
  Map<String, dynamic>? _stats;
  List<dynamic> _logs = [];
  bool _busy = false;
  String? _statusMsg;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    try {
      final s = await _api.getStats();
      final l = await _api.getLogs();
      if (mounted) {
        setState(() {
          _stats = s;
          _logs = l;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _statusMsg = 'Error: $e');
    }
  }

  Future<void> _pickAndUploadPdf() async {
    if (_schemeNameCtrl.text.trim().isEmpty) {
      setState(() => _statusMsg = 'Enter a Scheme Name before uploading PDF.');
      return;
    }
    final res = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf'],
      withData: true,
    );
    if (res == null || res.files.single.bytes == null) return;

    setState(() => _busy = true);
    try {
      final out = await _api.uploadPdf(
        bytes: res.files.single.bytes!,
        filename: res.files.single.name,
        schemeName: _schemeNameCtrl.text.trim(),
        classification: _pdfClass,
        stateName: _pdfClass == 'State' ? 'Tamil Nadu' : null,
      );
      setState(() => _statusMsg = 'PDF ingested: ${out['scheme_id']}');
      await _refresh();
    } catch (e) {
      setState(() => _statusMsg = 'Upload error: $e');
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _reindex() async {
    setState(() => _busy = true);
    try {
      final out = await _api.reindex();
      setState(() =>
          _statusMsg = 'Reindexed ${out['schemes']} schemes (${out['chunks']} chunks).');
      await _refresh();
    } catch (e) {
      setState(() => _statusMsg = 'Reindex error: $e');
    } finally {
      setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Cloud Backend URL',
                    style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _urlCtrl,
                        decoration: const InputDecoration(
                            border: OutlineInputBorder(), isDense: true),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: () {
                        ApiConfig.baseUrl = _urlCtrl.text.trim();
                        _refresh();
                      },
                      child: const Text('Connect'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        if (_stats != null)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Data Quality & Coverage Report',
                      style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 6),
                  Text('Total Validated Schemes: ${_stats!['total_schemes']} '
                      '(Central: ${_stats!['central_schemes']}, Tamil Nadu: ${_stats!['state_schemes']})'),
                  Text('Verified Official: ${_stats!['verified_official_schemes']} | Demo: ${_stats!['demo_schemes']}'),
                  Text('Last Updated: ${_stats!['last_updated']}'),
                  if ((_stats!['incomplete_categories'] as List).isNotEmpty)
                    Text(
                      'Incomplete Categories: ${(_stats!['incomplete_categories'] as List).join(', ')}',
                      style: TextStyle(color: Colors.orange.shade900),
                    ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: _busy ? null : _reindex,
                    icon: const Icon(Icons.refresh),
                    label: const Text('Rebuild FAISS & BM25 Indexes'),
                  ),
                ],
              ),
            ),
          ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Manual Official PDF Upload',
                    style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                TextField(
                  controller: _schemeNameCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Scheme Name',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  value: _pdfClass,
                  decoration: const InputDecoration(
                    labelText: 'Classification',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  items: const [
                    DropdownMenuItem(value: 'Central', child: Text('Central Government')),
                    DropdownMenuItem(value: 'State', child: Text('Tamil Nadu Government')),
                  ],
                  onChanged: (v) => setState(() => _pdfClass = v ?? 'Central'),
                ),
                const SizedBox(height: 10),
                FilledButton.icon(
                  onPressed: _busy ? null : _pickAndUploadPdf,
                  icon: const Icon(Icons.upload_file),
                  label: const Text('Select & Ingest Official PDF'),
                ),
              ],
            ),
          ),
        ),
        if (_statusMsg != null) ...[
          const SizedBox(height: 8),
          Text(_statusMsg!, style: const TextStyle(fontWeight: FontWeight.bold)),
        ],
        const SizedBox(height: 12),
        Text('Ingestion & Processing Logs',
            style: Theme.of(context).textTheme.titleMedium),
        ..._logs.take(15).map(
              (log) => ListTile(
                dense: true,
                leading: Icon(
                  log['status'] == 'failed' ? Icons.error : Icons.check_circle,
                  size: 18,
                  color: log['status'] == 'failed' ? Colors.red : Colors.green,
                ),
                title: Text('${log['event']}: ${log['detail']}'),
                subtitle: Text('${log['timestamp']}'),
              ),
            ),
      ],
    );
  }
}

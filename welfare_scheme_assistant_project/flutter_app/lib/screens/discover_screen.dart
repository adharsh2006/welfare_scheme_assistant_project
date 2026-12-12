import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/scheme_models.dart';
import '../services/api_service.dart';

class DiscoverScreen extends StatefulWidget {
  const DiscoverScreen({super.key});

  @override
  State<DiscoverScreen> createState() => _DiscoverScreenState();
}

class _DiscoverScreenState extends State<DiscoverScreen> {
  final ApiService _api = ApiService();
  final _ageCtrl = TextEditingController();
  final _incomeCtrl = TextEditingController();
  final _goalCtrl = TextEditingController();

  String? _gender;
  String _state = 'Tamil Nadu';
  String? _ruralUrban;
  String? _occupation;
  bool _isStudent = false;
  bool _loading = false;
  List<DiscoveryMatch> _central = [];
  List<DiscoveryMatch> _stateMatches = [];
  String? _error;

  Future<void> _discover() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final profile = <String, dynamic>{
        'state': _state,
        'student_status': _isStudent,
      };
      if (_ageCtrl.text.trim().isNotEmpty) {
        profile['age'] = int.tryParse(_ageCtrl.text.trim());
      }
      if (_incomeCtrl.text.trim().isNotEmpty) {
        profile['annual_family_income_inr'] =
            double.tryParse(_incomeCtrl.text.trim());
      }
      if (_gender != null) profile['gender'] = _gender;
      if (_ruralUrban != null) profile['rural_urban'] = _ruralUrban;
      if (_occupation != null) profile['occupation'] = _occupation;
      if (_goalCtrl.text.trim().isNotEmpty) {
        profile['free_text_goal'] = _goalCtrl.text.trim();
      }

      final res = await _api.discoverSchemes(profile);
      if (mounted) {
        setState(() {
          _central = res['central'] ?? [];
          _stateMatches = res['state'] ?? [];
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Widget _buildMatchCard(DiscoveryMatch m) {
    final isLikely = m.status.startsWith('Likely');
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Chip(
                  label: Text(
                    m.classification == 'Central'
                        ? 'Central Govt'
                        : 'State (${m.stateName ?? 'TN'})',
                    style: const TextStyle(fontSize: 12),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    m.status,
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      color: isLikely ? Colors.green.shade700 : Colors.orange.shade800,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(m.schemeName,
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.bold)),
            Text('${m.ministry} • ${m.schemeCategory}',
                style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 8),
            Text('Benefit: ${m.mainBenefit}'),
            if (m.whyItMatches.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text('Why it matches: ${m.whyItMatches.join("; ")}',
                  style: TextStyle(color: Colors.green.shade800)),
            ],
            if (m.missingInformation.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text('Missing info: ${m.missingInformation.join(", ")}',
                  style: TextStyle(color: Colors.orange.shade900)),
            ],
            const SizedBox(height: 8),
            Row(
              children: [
                Text('Verified: ${m.lastVerifiedDate}',
                    style: Theme.of(context).textTheme.bodySmall),
                const Spacer(),
                TextButton.icon(
                  onPressed: () {
                    final u = Uri.tryParse(m.officialApplicationUrl) ??
                        Uri.tryParse(m.supportingOfficialSource);
                    if (u != null) launchUrl(u);
                  },
                  icon: const Icon(Icons.open_in_new, size: 16),
                  label: const Text('Official Portal'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          'Enter optional profile details (no Aadhaar or ID numbers required):',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _ageCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                    labelText: 'Age', border: OutlineInputBorder(), isDense: true),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: DropdownButtonFormField<String?>(
                value: _gender,
                decoration: const InputDecoration(
                    labelText: 'Gender', border: OutlineInputBorder(), isDense: true),
                items: const [
                  DropdownMenuItem(value: null, child: Text('Skip')),
                  DropdownMenuItem(value: 'Female', child: Text('Female')),
                  DropdownMenuItem(value: 'Male', child: Text('Male')),
                ],
                onChanged: (v) => setState(() => _gender = v),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _incomeCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                    labelText: 'Annual Income (₹)',
                    border: OutlineInputBorder(),
                    isDense: true),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: DropdownButtonFormField<String?>(
                value: _occupation,
                decoration: const InputDecoration(
                    labelText: 'Occupation',
                    border: OutlineInputBorder(),
                    isDense: true),
                items: const [
                  DropdownMenuItem(value: null, child: Text('Skip')),
                  DropdownMenuItem(value: 'Student', child: Text('Student')),
                  DropdownMenuItem(value: 'Farmer', child: Text('Farmer')),
                  DropdownMenuItem(value: 'Entrepreneur', child: Text('Entrepreneur / MSME')),
                  DropdownMenuItem(value: 'Artisan', child: Text('Artisan')),
                  DropdownMenuItem(value: 'Street Vendor', child: Text('Street Vendor')),
                ],
                onChanged: (v) => setState(() {
                  _occupation = v;
                  if (v == 'Student') _isStudent = true;
                }),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: DropdownButtonFormField<String>(
                value: _state,
                decoration: const InputDecoration(
                    labelText: 'State', border: OutlineInputBorder(), isDense: true),
                items: const [
                  DropdownMenuItem(value: 'Tamil Nadu', child: Text('Tamil Nadu')),
                  DropdownMenuItem(value: 'Other India', child: Text('Other State (Central Only)')),
                ],
                onChanged: (v) => setState(() => _state = v ?? 'Tamil Nadu'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: DropdownButtonFormField<String?>(
                value: _ruralUrban,
                decoration: const InputDecoration(
                    labelText: 'Area', border: OutlineInputBorder(), isDense: true),
                items: const [
                  DropdownMenuItem(value: null, child: Text('Skip')),
                  DropdownMenuItem(value: 'Rural', child: Text('Rural')),
                  DropdownMenuItem(value: 'Urban', child: Text('Urban')),
                ],
                onChanged: (v) => setState(() => _ruralUrban = v),
              ),
            ),
          ],
        ),
        CheckboxListTile(
          value: _isStudent,
          onChanged: (v) => setState(() => _isStudent = v ?? false),
          title: const Text('Currently a college / school student'),
          contentPadding: EdgeInsets.zero,
        ),
        TextField(
          controller: _goalCtrl,
          decoration: const InputDecoration(
            labelText: 'What help are you looking for? (optional)',
            hintText: 'e.g. scholarship, housing, business loan, pension',
            border: OutlineInputBorder(),
            isDense: true,
          ),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: _loading ? null : _discover,
          icon: const Icon(Icons.search),
          label: const Text('Find Eligible Schemes (Central First)'),
        ),
        if (_error != null) ...[
          const SizedBox(height: 8),
          Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
        ],
        if (_central.isNotEmpty) ...[
          const SizedBox(height: 20),
          Text('Central Government Schemes (${_central.length})',
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          ..._central.map(_buildMatchCard),
        ],
        if (_stateMatches.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text('Tamil Nadu Government Schemes (${_stateMatches.length})',
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          ..._stateMatches.map(_buildMatchCard),
        ],
      ],
    );
  }
}

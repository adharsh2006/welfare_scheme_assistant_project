import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/scheme_models.dart';

class SchemeDetailScreen extends StatelessWidget {
  final SchemeRecord scheme;
  const SchemeDetailScreen({super.key, required this.scheme});

  Widget _row(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label,
              style:
                  const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
          const SizedBox(height: 2),
          Text(value),
          const Divider(height: 12),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(scheme.schemeShortName ?? scheme.schemeName)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Chip(
            label: Text(scheme.classification == 'Central'
                ? 'Central Government Scheme'
                : 'State Scheme (${scheme.stateName ?? 'Tamil Nadu'})'),
          ),
          const SizedBox(height: 8),
          Text(scheme.schemeName,
              style: Theme.of(context)
                  .textTheme
                  .headlineSmall
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 12),
          if (scheme.tamilSummary != null) ...[
            Card(
              color: Theme.of(context).colorScheme.secondaryContainer,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(scheme.tamilSummary!),
              ),
            ),
            const SizedBox(height: 12),
          ],
          _row('Ministry / Department', scheme.ministryOrDepartment),
          _row('Category', scheme.schemeCategory),
          _row('Target Beneficiaries', scheme.targetBeneficiaries),
          _row('Financial Benefits', scheme.financialBenefits),
          _row('Age Requirements', scheme.ageRequirements),
          _row('Income Requirements', scheme.incomeRequirements),
          _row('Gender Eligibility', scheme.genderEligibility),
          _row('Caste / Category', scheme.casteCategoryRequirements),
          _row('Education', scheme.educationRequirements),
          _row('Occupation', scheme.occupationRequirements),
          _row('Rural / Urban', scheme.ruralUrbanRequirements),
          _row(
            'Required Documents',
            scheme.requiredDocuments.isEmpty
                ? 'UNKNOWN'
                : scheme.requiredDocuments.map((d) => '• $d').join('\n'),
          ),
          _row('Application Procedure', scheme.applicationProcedure),
          _row('Application Deadline', scheme.applicationDeadline),
          _row('Last Verified Date', scheme.lastVerifiedDate),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            children: [
              FilledButton.icon(
                onPressed: () {
                  final u = Uri.tryParse(scheme.officialSourceUrl);
                  if (u != null) launchUrl(u);
                },
                icon: const Icon(Icons.verified),
                label: const Text('Official Source'),
              ),
              if (scheme.applicationUrl != 'UNKNOWN')
                OutlinedButton.icon(
                  onPressed: () {
                    final u = Uri.tryParse(scheme.applicationUrl);
                    if (u != null) launchUrl(u);
                  },
                  icon: const Icon(Icons.open_in_new),
                  label: const Text('Apply Portal'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

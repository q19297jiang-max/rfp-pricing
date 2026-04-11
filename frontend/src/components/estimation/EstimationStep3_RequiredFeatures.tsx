import { useState, useEffect } from 'react';
import { Check, ChevronDown, ChevronUp, Info } from 'lucide-react';

interface RequiredFeaturesProps {
  data: {
    projectType: string;
    features: string[];
  };
  onUpdate: (data: any) => void;
  onNext: () => void;
  onBack: () => void;
}

interface FeatureCategory {
  id: string;
  name: string;
  description: string;
  features: Feature[];
}

interface Feature {
  id: string;
  name: string;
  description: string;
  complexity: 'low' | 'medium' | 'high';
  popular: boolean;
}

// Feature categories and options by project type
const FEATURES_BY_PROJECT_TYPE: Record<string, FeatureCategory[]> = {
  credit_card: [
    {
      id: 'card_management',
      name: 'Card Management',
      description: 'Core card lifecycle management features',
      features: [
        { id: 'card_issuance', name: 'Card Issuance', description: 'End-to-end card issuance workflow', complexity: 'high', popular: true },
        { id: 'pin_management', name: 'PIN Management', description: 'PIN generation, delivery, and reset', complexity: 'medium', popular: true },
        { id: 'card_activation', name: 'Card Activation', description: 'Multi-channel activation (IVR, mobile, branch)', complexity: 'low', popular: true },
        { id: 'card_replacement', name: 'Card Replacement', description: 'Lost/stolen card replacement', complexity: 'medium', popular: false },
        { id: 'card_upgrade', name: 'Card Upgrade', description: 'Tier-based card upgrade programs', complexity: 'low', popular: false },
      ],
    },
    {
      id: 'security_fraud',
      name: 'Security & Fraud',
      description: 'Security controls and fraud prevention',
      features: [
        { id: 'fraud_detection', name: 'Real-time Fraud Detection', description: 'ML-based transaction monitoring', complexity: 'high', popular: true },
        { id: '3ds_secure', name: '3D Secure Authentication', description: 'EMV 3-D Secure protocol', complexity: 'medium', popular: true },
        { id: 'biometric_auth', name: 'Biometric Authentication', description: 'Fingerprint, face recognition', complexity: 'high', popular: false },
        { id: 'transaction_controls', name: 'Transaction Controls', description: 'Spending limits, merchant restrictions', complexity: 'medium', popular: true },
        { id: 'alert_notifications', name: 'Alert Notifications', description: 'Real-time transaction alerts', complexity: 'low', popular: true },
      ],
    },
    {
      id: 'payments',
      name: 'Payments',
      description: 'Payment processing and settlement',
      features: [
        { id: 'contactless', name: 'Contactless Payments', description: 'NFC tap-to-pay functionality', complexity: 'medium', popular: true },
        { id: 'mobile_payments', name: 'Mobile Wallet Integration', description: 'Apple Pay, Google Pay, Samsung Pay', complexity: 'medium', popular: true },
        { id: 'qr_payments', name: 'QR Code Payments', description: 'Static and dynamic QR codes', complexity: 'low', popular: false },
        { id: 'instant_issuance', name: 'Instant Issuance', description: 'In-branch immediate card printing', complexity: 'medium', popular: false },
      ],
    },
    {
      id: 'customer_experience',
      name: 'Customer Experience',
      description: 'Self-service and customer engagement',
      features: [
        { id: 'mobile_app', name: 'Mobile App', description: 'Native iOS and Android apps', complexity: 'high', popular: true },
        { id: 'web_portal', name: 'Web Portal', description: 'Online banking interface', complexity: 'medium', popular: true },
        { id: 'customer_support', name: 'Customer Support Tools', description: 'Agent dashboard for support', complexity: 'medium', popular: true },
        { id: 'rewards_program', name: 'Rewards Program', description: 'Points, cashback, tiered benefits', complexity: 'high', popular: false },
        { id: 'card_design', name: 'Custom Card Design', description: 'Personalized card images', complexity: 'low', popular: false },
      ],
    },
  ],
  digital_wallet: [
    {
      id: 'wallet_core',
      name: 'Wallet Core',
      description: 'Essential wallet functionality',
      features: [
        { id: 'account_creation', name: 'Account Creation', description: 'KYC-based onboarding', complexity: 'medium', popular: true },
        { id: 'wallet_funding', name: 'Wallet Funding', description: 'Bank transfer, card, cash-in', complexity: 'medium', popular: true },
        { id: 'p2p_payments', name: 'P2P Payments', description: 'Person-to-person transfers', complexity: 'high', popular: true },
        { id: 'qr_code', name: 'QR Code Generation', description: 'Static and dynamic QR codes', complexity: 'low', popular: true },
        { id: 'transaction_history', name: 'Transaction History', description: 'Comprehensive activity log', complexity: 'low', popular: true },
      ],
    },
    {
      id: 'payments_merchants',
      name: 'Payments & Merchants',
      description: 'Payment acceptance and merchant network',
      features: [
        { id: 'merchant_payments', name: 'Merchant Payments', description: 'Pay at registered merchants', complexity: 'medium', popular: true },
        { id: 'bill_payments', name: 'Bill Payments', description: 'Utility and service bill payments', complexity: 'medium', popular: true },
        { id: 'in_app_payments', name: 'In-App Payments', description: 'Checkout integration', complexity: 'high', popular: false },
        { id: 'merchant_onboarding', name: 'Merchant Onboarding', description: 'Merchant registration workflow', complexity: 'high', popular: false },
      ],
    },
    {
      id: 'security',
      name: 'Security',
      description: 'Security and fraud prevention',
      features: [
        { id: '2fa', name: 'Two-Factor Auth', description: 'SMS, email, authenticator app', complexity: 'medium', popular: true },
        { id: 'biometric', name: 'Biometric Login', description: 'Fingerprint, face recognition', complexity: 'high', popular: true },
        { id: 'fraud_monitoring', name: 'Fraud Monitoring', description: 'Real-time transaction monitoring', complexity: 'high', popular: true },
        { id: 'device_binding', name: 'Device Binding', description: 'Trusted device management', complexity: 'low', popular: false },
      ],
    },
  ],
  payment_gateway: [
    {
      id: 'processing',
      name: 'Payment Processing',
      description: 'Core payment processing capabilities',
      features: [
        { id: 'multi_acquirer', name: 'Multi-Acquirer Routing', description: 'Dynamic acquirer selection', complexity: 'high', popular: true },
        { id: 'transaction_switching', name: 'Transaction Switching', description: 'High-volume transaction routing', complexity: 'high', popular: true },
        { id: 'settlement', name: 'Settlement Processing', description: 'Automated settlement workflows', complexity: 'high', popular: true },
        { id: 'reconciliation', name: 'Reconciliation', description: 'Automated reconciliation engine', complexity: 'medium', popular: true },
        { id: 'chargeback_handling', name: 'Chargeback Handling', description: 'Dispute management workflow', complexity: 'medium', popular: true },
      ],
    },
    {
      id: 'integrations',
      name: 'Integrations',
      description: 'Third-party integrations',
      features: [
        { id: 'card_scheme_api', name: 'Card Scheme APIs', description: 'Visa, Mastercard, Amex', complexity: 'high', popular: true },
        { id: '3ds_integration', name: '3DS Integration', description: '3D Secure authentication', complexity: 'medium', popular: true },
        { id: 'tokenization', name: 'Tokenization', description: 'EMVCo tokenization', complexity: 'high', popular: false },
        { id: 'fraud_tools', name: 'Fraud Tools Integration', description: 'Third-party fraud services', complexity: 'medium', popular: false },
      ],
    },
    {
      id: 'monitoring',
      name: 'Monitoring & Reporting',
      description: 'Transaction monitoring and analytics',
      features: [
        { id: 'real_time_monitoring', name: 'Real-time Monitoring', description: 'Live transaction tracking', complexity: 'high', popular: true },
        { id: 'analytics_dashboard', name: 'Analytics Dashboard', description: 'Business intelligence reports', complexity: 'medium', popular: true },
        { id: 'alerting', name: 'Alert System', description: 'Customizable alerts', complexity: 'medium', popular: true },
        { id: 'audit_trail', name: 'Audit Trail', description: 'Complete transaction history', complexity: 'low', popular: true },
      ],
    },
  ],
  mobile_banking: [
    {
      id: 'core_banking',
      name: 'Core Banking',
      description: 'Essential banking features',
      features: [
        { id: 'account_management', name: 'Account Management', description: 'View accounts, balances, statements', complexity: 'medium', popular: true },
        { id: 'transfers', name: 'Fund Transfers', description: 'Internal and external transfers', complexity: 'high', popular: true },
        { id: 'bill_payment', name: 'Bill Payment', description: 'Pay bills and utilities', complexity: 'medium', popular: true },
        { id: 'check_deposit', name: 'Mobile Check Deposit', description: 'RDC with image capture', complexity: 'high', popular: true },
        { id: 'card_management', name: 'Card Management', description: 'View and control cards', complexity: 'medium', popular: true },
      ],
    },
    {
      id: 'investments',
      name: 'Investments & Savings',
      description: 'Wealth management features',
      features: [
        { id: 'fd_rd', name: 'FD/RD Management', description: 'Fixed and recurring deposits', complexity: 'medium', popular: false },
        { id: 'investment_portfolio', name: 'Investment Portfolio', description: 'View investments and returns', complexity: 'high', popular: false },
        { id: 'goal_based_saving', name: 'Goal-Based Saving', description: 'Savings goal tracking', complexity: 'low', popular: false },
      ],
    },
    {
      id: 'engagement',
      name: 'Customer Engagement',
      description: 'Customer service and engagement',
      features: [
        { id: 'chat_support', name: 'In-App Chat Support', description: 'Live agent chat', complexity: 'medium', popular: true },
        { id: 'offers_promotions', name: 'Offers & Promotions', description: 'Targeted marketing offers', complexity: 'medium', popular: true },
        { id: 'financial_wellness', name: 'Financial Wellness', description: 'Budgeting and insights', complexity: 'high', popular: false },
      ],
    },
  ],
  core_banking: [
    {
      id: 'core_accounts',
      name: 'Core Account Processing',
      description: 'Account lifecycle and processing',
      features: [
        { id: 'account_ledger', name: 'Account Ledger', description: 'General ledger and sub-ledgers', complexity: 'high', popular: true },
        { id: 'interest_calculation', name: 'Interest Calculation', description: 'Daily interest processing', complexity: 'high', popular: true },
        { id: 'fees_charges', name: 'Fees & Charges', description: 'Automated fee application', complexity: 'medium', popular: true },
        { id: 'account_closure', name: 'Account Closure', description: 'Closure workflow with checks', complexity: 'medium', popular: true },
        { id: 'dormancy', name: 'Dormancy Management', description: 'Dormant account handling', complexity: 'low', popular: false },
      ],
    },
    {
      id: 'payments_clearing',
      name: 'Payments & Clearing',
      description: 'Payment processing and clearing',
      features: [
        { id: 'ach_processing', name: 'ACH Processing', description: 'Automated clearing house', complexity: 'high', popular: true },
        { id: 'wire_transfers', name: 'Wire Transfers', description: 'Domestic and international wires', complexity: 'high', popular: true },
        { id: 'check_clearing', name: 'Check Clearing', description: 'Check truncation and clearing', complexity: 'high', popular: false },
        { id: 'fast_payments', name: 'Fast Payments', description: 'Real-time payment rails', complexity: 'high', popular: false },
      ],
    },
    {
      id: 'regulatory',
      name: 'Regulatory Compliance',
      description: 'Regulatory reporting and compliance',
      features: [
        { id: 'kyc_aml', name: 'KYC/AML', description: 'Compliance monitoring', complexity: 'high', popular: true },
        { id: 'regulatory_reports', name: 'Regulatory Reports', description: 'Automated report generation', complexity: 'high', popular: true },
        { id: 'audit_compliance', name: 'Audit & Compliance', description: 'Internal audit tools', complexity: 'medium', popular: true },
        { id: 'fraud_monitoring', name: 'Fraud Monitoring', description: 'Real-time fraud detection', complexity: 'high', popular: true },
      ],
    },
  ],
  card_processing: [
    {
      id: 'authorization',
      name: 'Authorization Processing',
      description: 'Real-time authorization engine',
      features: [
        { id: 'auth_switch', name: 'Authorization Switch', description: 'High-performance transaction routing', complexity: 'high', popular: true },
        { id: 'pin_processing', name: 'PIN Processing', description: 'PIN verification and validation', complexity: 'high', popular: true },
        { id: 'risk_scoring', name: 'Real-time Risk Scoring', description: 'Transaction risk evaluation', complexity: 'high', popular: true },
        { id: 'velocity_checks', name: 'Velocity Checks', description: 'Transaction frequency limits', complexity: 'medium', popular: true },
      ],
    },
    {
      id: 'clearing_settlement',
      name: 'Clearing & Settlement',
      description: 'Post-transaction processing',
      features: [
        { id: 'clearing_engine', name: 'Clearing Engine', description: 'Batch clearing processing', complexity: 'high', popular: true },
        { id: 'settlement', name: 'Settlement Processing', description: 'Multi-party settlement', complexity: 'high', popular: true },
        { id: 'chargebacks', name: 'Chargeback Processing', description: 'Dispute resolution', complexity: 'medium', popular: true },
        { id: 'interchange', name: 'Interchange Calculation', description: 'Fee calculation engine', complexity: 'medium', popular: true },
      ],
    },
    {
      id: 'network_management',
      name: 'Network Management',
      description: 'Card network operations',
      features: [
        { id: 'card_network', name: 'Card Network Integration', description: 'Visa, Mastercard, etc.', complexity: 'high', popular: true },
        { id: 'atm_network', name: 'ATM Network', description: 'ATM transaction processing', complexity: 'high', popular: true },
        { id: 'pos_network', name: 'POS Network', description: 'POS terminal management', complexity: 'medium', popular: true },
        { id: 'tokenization', name: 'Tokenization Service', description: 'Network tokenization', complexity: 'high', popular: false },
      ],
    },
  ],
};

export default function EstimationStep3_RequiredFeatures({
  data,
  onUpdate,
  onNext,
  onBack,
}: RequiredFeaturesProps) {
  const [selectedFeatures, setSelectedFeatures] = useState<string[]>(data.features || []);
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(new Set());

  const projectType = data.projectType || 'credit_card';
  const categories = FEATURES_BY_PROJECT_TYPE[projectType] || FEATURES_BY_PROJECT_TYPE.credit_card;

  // Expand first category by default
  useEffect(() => {
    if (categories.length > 0 && expandedCategories.size === 0) {
      setExpandedCategories(new Set([categories[0].id]));
    }
  }, [categories]);

  useEffect(() => {
    onUpdate({
      features: selectedFeatures,
    });
  }, [selectedFeatures, onUpdate]);

  const toggleFeature = (featureId: string) => {
    setSelectedFeatures(prev =>
      prev.includes(featureId)
        ? prev.filter(f => f !== featureId)
        : [...prev, featureId]
    );
  };

  const toggleCategory = (categoryId: string) => {
    setExpandedCategories(prev => {
      const newSet = new Set(prev);
      if (newSet.has(categoryId)) {
        newSet.delete(categoryId);
      } else {
        newSet.add(categoryId);
      }
      return newSet;
    });
  };

  const getComplexityColor = (complexity: string) => {
    switch (complexity) {
      case 'low':
        return 'bg-green-100 text-green-800';
      case 'medium':
        return 'bg-yellow-100 text-yellow-800';
      case 'high':
        return 'bg-red-100 text-red-800';
      default:
        return 'bg-gray-100 text-gray-800';
    }
  };

  const popularFeatures = categories.flatMap(cat =>
    cat.features.filter(f => f.popular).map(f => f.id)
  );

  const selectPopular = () => {
    setSelectedFeatures(popularFeatures);
  };

  const clearAll = () => {
    setSelectedFeatures([]);
  };

  const totalFeatures = categories.reduce((sum, cat) => sum + cat.features.length, 0);
  const selectedCount = selectedFeatures.length;

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Required Features</h2>
          <p className="text-sm text-gray-600 mt-1">
            Select the features you need for your {projectType.replace('_', ' ')} project
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={selectPopular}
            className="px-3 py-1.5 text-sm bg-blue-50 text-blue-700 rounded-lg hover:bg-blue-100 transition-colors"
          >
            Select Popular
          </button>
          <button
            type="button"
            onClick={clearAll}
            className="px-3 py-1.5 text-sm bg-gray-50 text-gray-700 rounded-lg hover:bg-gray-100 transition-colors"
          >
            Clear All
          </button>
        </div>
      </div>

      {/* Selection Summary */}
      <div className="mb-6 bg-blue-50 border border-blue-200 rounded-lg p-4 flex items-center gap-3">
        <Info className="h-5 w-5 text-blue-600 flex-shrink-0" />
        <div className="text-sm text-blue-700">
          <span className="font-medium">{selectedCount}</span> of {totalFeatures} features selected
          {selectedCount > 0 && (
            <span className="ml-2">({selectedCount * 10}% complexity estimate)</span>
          )}
        </div>
      </div>

      {/* Feature Categories */}
      <div className="space-y-4 mb-6">
        {categories.map(category => (
          <div
            key={category.id}
            className="border border-gray-200 rounded-lg overflow-hidden"
          >
            <button
              type="button"
              onClick={() => toggleCategory(category.id)}
              className="w-full px-4 py-3 flex items-center justify-between bg-gray-50 hover:bg-gray-100 transition-colors"
            >
              <div className="text-left">
                <div className="font-medium text-gray-900">{category.name}</div>
                <div className="text-sm text-gray-500">{category.description}</div>
              </div>
              {expandedCategories.has(category.id) ? (
                <ChevronUp className="h-5 w-5 text-gray-400" />
              ) : (
                <ChevronDown className="h-5 w-5 text-gray-400" />
              )}
            </button>

            {expandedCategories.has(category.id) && (
              <div className="p-4 bg-white border-t border-gray-200">
                <div className="grid grid-cols-1 gap-3">
                  {category.features.map(feature => (
                    <button
                      key={feature.id}
                      type="button"
                      onClick={() => toggleFeature(feature.id)}
                      className={`p-4 rounded-lg border-2 text-left transition-all ${
                        selectedFeatures.includes(feature.id)
                          ? 'border-primary-500 bg-primary-50'
                          : 'border-gray-200 hover:border-gray-300'
                      }`}
                    >
                      <div className="flex items-start justify-between">
                        <div className="flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-gray-900">{feature.name}</span>
                            {feature.popular && (
                              <span className="px-2 py-0.5 text-xs bg-blue-100 text-blue-700 rounded-full">
                                Popular
                              </span>
                            )}
                          </div>
                          <div className="text-sm text-gray-500 mt-1">{feature.description}</div>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className={`px-2 py-1 text-xs font-medium rounded-full ${getComplexityColor(feature.complexity)}`}>
                            {feature.complexity}
                          </span>
                          {selectedFeatures.includes(feature.id) && (
                            <div className="w-6 h-6 rounded-full bg-primary-500 flex items-center justify-center">
                              <Check className="h-4 w-4 text-white" />
                            </div>
                          )}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Navigation */}
      <div className="flex justify-between">
        <button
          onClick={onBack}
          className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
        >
          ← Back
        </button>
        <button
          onClick={onNext}
          className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
        >
          Continue to Customizations →
        </button>
      </div>
    </div>
  );
}

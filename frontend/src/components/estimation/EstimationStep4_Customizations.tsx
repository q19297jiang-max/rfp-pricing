import { useState, useEffect } from 'react';
import { Plus, Trash2, AlertTriangle, Info, ChevronDown, ChevronUp } from 'lucide-react';

interface CustomizationsProps {
  data: {
    projectType: string;
    customizations: Array<{
      id: string;
      type: string;
      complexity: 'low' | 'medium' | 'high';
    }>;
  };
  onUpdate: (data: any) => void;
  onNext: () => void;
  onBack: () => void;
}

interface CustomizationCategory {
  id: string;
  name: string;
  description: string;
  options: CustomizationOption[];
}

interface CustomizationOption {
  id: string;
  name: string;
  description: string;
  complexity: 'low' | 'medium' | 'high';
  impact: string;
}

// Customization categories by project type
const CUSTOMIZATIONS_BY_PROJECT_TYPE: Record<string, CustomizationCategory[]> = {
  credit_card: [
    {
      id: 'branding',
      name: 'Branding & Design',
      description: 'Customize the visual appearance of cards and interfaces',
      options: [
        {
          id: 'custom_card_art',
          name: 'Custom Card Art',
          description: 'Unique card designs, premium finishes, metal cards',
          complexity: 'medium',
          impact: 'Increases per-card cost by 10-50%',
        },
        {
          id: 'white_label_mobile',
          name: 'White-Label Mobile App',
          description: 'Fully branded mobile application',
          complexity: 'high',
          impact: 'Adds 200-400 hours to development',
        },
        {
          id: 'custom_ui_themes',
          name: 'Custom UI Themes',
          description: 'Custom color schemes, fonts, layouts',
          complexity: 'low',
          impact: 'Adds 40-80 hours to development',
        },
      ],
    },
    {
      id: 'integrations',
      name: 'System Integrations',
      description: 'Connect with existing banking systems',
      options: [
        {
          id: 'core_banking_integration',
          name: 'Core Banking Integration',
          description: 'Direct connection to core banking system',
          complexity: 'high',
          impact: 'Adds 400-800 hours, requires middleware',
        },
        {
          id: 'payment_network_integration',
          name: 'Payment Network Integration',
          description: 'Direct connectivity to Visa/Mastercard/American Express',
          complexity: 'high',
          impact: 'Certification adds 6-12 weeks',
        },
        {
          id: 'fraud_system_integration',
          name: 'Fraud System Integration',
          description: 'Connect to enterprise fraud detection systems',
          complexity: 'medium',
          impact: 'Adds 100-200 hours',
        },
        {
          id: 'crm_integration',
          name: 'CRM Integration',
          description: 'Salesforce, Oracle, or custom CRM',
          complexity: 'low',
          impact: 'Adds 40-80 hours',
        },
      ],
    },
    {
      id: 'advanced_features',
      name: 'Advanced Features',
      description: 'Premium capabilities and specialized functionality',
      options: [
        {
          id: 'instant_issuance',
          name: 'Instant Issuance',
          description: 'In-branch immediate card printing and activation',
          complexity: 'high',
          impact: 'Hardware costs: $50K-$200K',
        },
        {
          id: 'virtual_cards',
          name: 'Virtual Cards',
          description: 'Instant digital card issuance',
          complexity: 'medium',
          impact: 'Adds 150-300 hours',
        },
        {
          id: 'contactless_only',
          name: 'Contactless-Only Cards',
          description: 'No magnetic stripe, premium security',
          complexity: 'low',
          impact: 'Minimal impact, improves security',
        },
        {
          id: 'biometric_cards',
          name: 'Biometric Cards',
          description: 'Fingerprint-embedded cards',
          complexity: 'high',
          impact: 'Per-card cost increases by $15-$30',
        },
      ],
    },
    {
      id: 'compliance',
      name: 'Compliance & Security',
      description: 'Regulatory requirements and security enhancements',
      options: [
        {
          id: 'pci_dss_level1',
          name: 'PCI DSS Level 1',
          description: 'Highest PCI compliance level',
          complexity: 'high',
          impact: 'Annual audit costs: $50K-$150K',
        },
        {
          id: 'multi_region_compliance',
          name: 'Multi-Region Compliance',
          description: 'GDPR, PSD2, local regulations',
          complexity: 'high',
          impact: 'Adds 300-500 hours for compliance work',
        },
        {
          id: 'enhanced_kyc',
          name: 'Enhanced KYC',
          description: 'Advanced identity verification',
          complexity: 'medium',
          impact: 'Ongoing cost: $0.50-$2 per customer',
        },
      ],
    },
  ],
  digital_wallet: [
    {
      id: 'platform_support',
      name: 'Platform Support',
      description: 'Additional platforms and devices',
      options: [
        {
          id: 'ios_android',
          name: 'iOS & Android Native Apps',
          description: 'Native applications for both platforms',
          complexity: 'high',
          impact: 'Adds 400-600 hours',
        },
        {
          id: 'huawei_harmony',
          name: 'Huawei HarmonyOS',
          description: 'Support for Huawei app gallery',
          complexity: 'medium',
          impact: 'Adds 150-250 hours',
        },
        {
          id: 'web_app',
          name: 'Progressive Web App',
          description: 'Browser-based wallet',
          complexity: 'low',
          impact: 'Adds 100-150 hours',
        },
      ],
    },
    {
      id: 'payment_methods',
      name: 'Payment Methods',
      description: 'Supported funding and withdrawal options',
      options: [
        {
          id: 'bank_transfer',
          name: 'Bank Transfer Integration',
          description: 'ACH, SEPA, wire transfers',
          complexity: 'high',
          impact: 'Adds 200-400 hours',
        },
        {
          id: 'card_funding',
          name: 'Card Funding',
          description: 'Load wallet with debit/credit cards',
          complexity: 'medium',
          impact: 'Adds 150-250 hours + processing fees',
        },
        {
          id: 'cash_in_out',
          name: 'Cash In/Out Network',
          description: 'Physical cash deposit/withdrawal points',
          complexity: 'high',
          impact: 'Partnership costs, revenue sharing',
        },
        {
          id: 'crypto_support',
          name: 'Cryptocurrency Support',
          description: 'Bitcoin, Ethereum, stablecoins',
          complexity: 'high',
          impact: 'Adds 300-500 hours + compliance',
        },
      ],
    },
    {
      id: 'merchant_features',
      name: 'Merchant Features',
      description: 'B2B and merchant-facing capabilities',
      options: [
        {
          id: 'qr_ordering',
          name: 'QR Order & Pay',
          description: 'Restaurant/retail ordering system',
          complexity: 'medium',
          impact: 'Adds 200-300 hours',
        },
        {
          id: 'pos_integration',
          name: 'POS Integration',
          description: 'Direct integration with POS systems',
          complexity: 'high',
          impact: 'Adds 300-500 hours per major POS',
        },
        {
          id: 'merchant_dashboard',
          name: 'Merchant Dashboard',
          description: 'Analytics and reporting for merchants',
          complexity: 'medium',
          impact: 'Adds 150-200 hours',
        },
      ],
    },
  ],
  payment_gateway: [
    {
      id: 'acquirer_connections',
      name: 'Acquirer Connections',
      description: 'Payment acquirer integrations',
      options: [
        {
          id: 'multi_acquirer',
          name: 'Multi-Acquirer Support',
          description: 'Connect to multiple acquirers for redundancy',
          complexity: 'high',
          impact: 'Each acquirer adds 150-300 hours',
        },
        {
          id: 'local_acquirers',
          name: 'Local Acquirers',
          description: 'Regional acquirer connections',
          complexity: 'medium',
          impact: 'Each region adds 100-200 hours',
        },
        {
          id: 'cross_border',
          name: 'Cross-Border Routing',
          description: 'International payment optimization',
          complexity: 'high',
          impact: 'Adds 200-400 hours',
        },
      ],
    },
    {
      id: 'alternative_payments',
      name: 'Alternative Payment Methods',
      description: 'Beyond traditional card payments',
      options: [
        {
          id: 'installments',
          name: 'Installments/BNPL',
          description: 'Buy Now Pay Later integration',
          complexity: 'high',
          impact: 'Each provider adds 200-300 hours',
        },
        {
          id: 'digital_wallets',
          name: 'Digital Wallets',
          description: 'Apple Pay, Google Pay, PayPal',
          complexity: 'medium',
          impact: 'Each wallet adds 80-150 hours',
        },
        {
          id: 'bank_payments',
          name: 'Bank Payments',
          description: 'Direct bank-to-bank transfers',
          complexity: 'medium',
          impact: 'Adds 150-250 hours',
        },
      ],
    },
    {
      id: 'enterprise_features',
      name: 'Enterprise Features',
      description: 'High-volume and specialized capabilities',
      options: [
        {
          id: 'smart_routing',
          name: 'Intelligent Routing',
          description: 'AI-based transaction routing optimization',
          complexity: 'high',
          impact: 'Adds 400-600 hours + ML infrastructure',
        },
        {
          id: 'vault_integration',
          name: 'PCI Vault Integration',
          description: 'Tokenization and secure storage',
          complexity: 'high',
          impact: 'Adds 300-500 hours',
        },
        {
          id: 'white_label',
          name: 'White-Label Gateway',
          description: 'Reseller/ISO capabilities',
          complexity: 'high',
          impact: 'Adds 500-800 hours',
        },
      ],
    },
  ],
  mobile_banking: [
    {
      id: 'authentication',
      name: 'Authentication & Security',
      description: 'Advanced authentication methods',
      options: [
        {
          id: 'biometric_auth',
          name: 'Biometric Authentication',
          description: 'Fingerprint, face recognition, voice',
          complexity: 'medium',
          impact: 'Adds 150-250 hours',
        },
        {
          id: 'behavioral_biometrics',
          name: 'Behavioral Biometrics',
          description: 'Pattern recognition, typing analysis',
          complexity: 'high',
          impact: 'Adds 300-500 hours + ML costs',
        },
        {
          id: 'step_up_auth',
          name: 'Step-Up Authentication',
          description: 'Risk-based authentication challenges',
          complexity: 'medium',
          impact: 'Adds 100-200 hours',
        },
      ],
    },
    {
      id: 'wealth_management',
      name: 'Wealth Management',
      description: 'Investment and savings features',
      options: [
        {
          id: 'investment_products',
          name: 'Investment Products',
          description: 'Mutual funds, stocks, bonds',
          complexity: 'high',
          impact: 'Adds 500-800 hours + regulatory',
        },
        {
          id: 'robo_advisor',
          name: 'Robo-Advisor',
          description: 'AI-powered investment advice',
          complexity: 'high',
          impact: 'Adds 600-1000 hours + ML infrastructure',
        },
        {
          id: 'goal_planning',
          name: 'Goal Planning',
          description: 'Savings goals and projections',
          complexity: 'low',
          impact: 'Adds 80-120 hours',
        },
      ],
    },
    {
      id: 'customer_engagement',
      name: 'Customer Engagement',
      description: 'Personalization and communication',
      options: [
        {
          id: 'personalized_offers',
          name: 'Personalized Offers',
          description: 'AI-based offer recommendations',
          complexity: 'medium',
          impact: 'Adds 200-300 hours + ML costs',
        },
        {
          id: 'chat_banking',
          name: 'Chat Banking',
          description: 'In-app messaging with agents',
          complexity: 'medium',
          impact: 'Adds 150-250 hours',
        },
        {
          id: 'voice_assistant',
          name: 'Voice Assistant',
          description: 'Voice banking commands',
          complexity: 'high',
          impact: 'Adds 300-500 hours',
        },
      ],
    },
  ],
  core_banking: [
    {
      id: 'deployment',
      name: 'Deployment Options',
      description: 'Infrastructure and hosting',
      options: [
        {
          id: 'cloud_native',
          name: 'Cloud-Native Architecture',
          description: 'Kubernetes, microservices, auto-scaling',
          complexity: 'high',
          impact: 'Increases infrastructure costs by 30-50%',
        },
        {
          id: 'hybrid_cloud',
          name: 'Hybrid Cloud',
          description: 'On-premise + cloud combination',
          complexity: 'high',
          impact: 'Adds 400-600 hours for integration',
        },
        {
          id: 'multi_region',
          name: 'Multi-Region Deployment',
          description: 'Geographic distribution',
          complexity: 'high',
          impact: 'Doubles infrastructure costs',
        },
      ],
    },
    {
      id: 'legacy_integration',
      name: 'Legacy Integration',
      description: 'Connect with existing systems',
      options: [
        {
          id: 'mainframe_integration',
          name: 'Mainframe Integration',
          description: 'CICS, IMS, batch processing',
          complexity: 'high',
          impact: 'Adds 600-1000 hours',
        },
        {
          id: 'middleware_layer',
          name: 'ESB/Middleware Layer',
          description: 'Integration bus architecture',
          complexity: 'high',
          impact: 'Adds 400-700 hours + licensing',
        },
        {
          id: 'data_migration',
          name: 'Data Migration',
          description: 'Historical data migration',
          complexity: 'high',
          impact: 'Adds 300-600 hours',
        },
      ],
    },
    {
      id: 'regulatory',
      name: 'Regulatory & Compliance',
      description: 'Compliance requirements',
      options: [
        {
          id: 'basel_reporting',
          name: 'Basel Reporting',
          description: 'Risk and capital reporting',
          complexity: 'high',
          impact: 'Adds 400-600 hours',
        },
        {
          id: 'stress_testing',
          name: 'Stress Testing Framework',
          description: 'Regulatory stress tests',
          complexity: 'high',
          impact: 'Adds 500-800 hours',
        },
        {
          id: 'audit_trail',
          name: 'Comprehensive Audit Trail',
          description: 'Full transaction logging',
          complexity: 'medium',
          impact: 'Adds 200-300 hours',
        },
      ],
    },
  ],
  card_processing: [
    {
      id: 'performance',
      name: 'Performance & Scalability',
      description: 'High-volume processing capabilities',
      options: [
        {
          id: 'high_availability',
          name: 'High Availability',
          description: '99.99%+ uptime, active-active',
          complexity: 'high',
          impact: 'Doubles infrastructure costs',
        },
        {
          id: 'disaster_recovery',
          name: 'Disaster Recovery',
          description: 'Hot standby, instant failover',
          complexity: 'high',
          impact: 'Adds 50-100% infrastructure cost',
        },
        {
          id: 'load_balancing',
          name: 'Advanced Load Balancing',
          description: 'Geographic routing, traffic shaping',
          complexity: 'medium',
          impact: 'Adds 150-250 hours',
        },
      ],
    },
    {
      id: 'network_support',
      name: 'Network Support',
      description: 'Payment network connections',
      options: [
        {
          id: 'visa_direct',
          name: 'Visa Direct',
          description: 'Real-time push payments',
          complexity: 'medium',
          impact: 'Certification: 8-12 weeks',
        },
        {
          id: 'mastercard_send',
          name: 'Mastercard Send',
          description: 'Real-time P2P transfers',
          complexity: 'medium',
          impact: 'Certification: 8-12 weeks',
        },
        {
          id: 'local_schemes',
          name: 'Local Card Schemes',
          description: 'Regional domestic networks',
          complexity: 'high',
          impact: 'Each scheme adds 200-400 hours',
        },
      ],
    },
    {
      id: 'analytics',
      name: 'Analytics & Reporting',
      description: 'Business intelligence and reporting',
      options: [
        {
          id: 'real_time_analytics',
          name: 'Real-Time Analytics',
          description: 'Live transaction monitoring',
          complexity: 'high',
          impact: 'Adds 400-600 hours',
        },
        {
          id: 'predictive_analytics',
          name: 'Predictive Analytics',
          description: 'ML-based fraud and churn prediction',
          complexity: 'high',
          impact: 'Adds 500-800 hours + ML costs',
        },
        {
          id: 'custom_reports',
          name: 'Custom Report Builder',
          description: 'User-defined reports',
          complexity: 'medium',
          impact: 'Adds 200-300 hours',
        },
      ],
    },
  ],
};

export default function EstimationStep4_Customizations({
  data,
  onUpdate,
  onNext,
  onBack,
}: CustomizationsProps) {
  const [customizations, setCustomizations] = useState<
    Array<{ id: string; type: string; complexity: 'low' | 'medium' | 'high' }>
  >(data.customizations || []);
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(new Set());

  const projectType = data.projectType || 'credit_card';
  const categories = CUSTOMIZATIONS_BY_PROJECT_TYPE[projectType] || CUSTOMIZATIONS_BY_PROJECT_TYPE.credit_card;

  // Expand first category by default
  useEffect(() => {
    if (categories.length > 0 && expandedCategories.size === 0) {
      setExpandedCategories(new Set([categories[0].id]));
    }
  }, [categories]);

  useEffect(() => {
    onUpdate({
      customizations,
    });
  }, [customizations, onUpdate]);

  const addCustomization = (type: string, complexity: 'low' | 'medium' | 'high') => {
    const id = `custom-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
    setCustomizations(prev => [...prev, { id, type, complexity }]);
  };

  const removeCustomization = (id: string) => {
    setCustomizations(prev => prev.filter(c => c.id !== id));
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

  const getComplexityScore = (complexity: string) => {
    switch (complexity) {
      case 'low':
        return 1;
      case 'medium':
        return 2;
      case 'high':
        return 3;
      default:
        return 0;
    }
  };

  const totalComplexity = customizations.reduce((sum, c) => sum + getComplexityScore(c.complexity), 0);
  const avgComplexity = customizations.length > 0 ? totalComplexity / customizations.length : 0;

  // Get all available options
  const allOptions = categories.flatMap(cat => cat.options);

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Customizations</h2>
      <p className="text-sm text-gray-600 mb-6">
        Select any customizations or specialized requirements for your {projectType.replace('_', ' ')} project
      </p>

      {/* Selected Customizations Summary */}
      {customizations.length > 0 && (
        <div className="mb-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Info className="h-5 w-5 text-blue-600" />
              <span className="font-medium text-blue-900">
                {customizations.length} Customization{customizations.length !== 1 ? 's' : ''} Selected
              </span>
            </div>
            {avgComplexity >= 2 && (
              <div className="flex items-center gap-1 text-amber-700">
                <AlertTriangle className="h-4 w-4" />
                <span className="text-sm">High complexity - may impact timeline</span>
              </div>
            )}
          </div>
          <div className="space-y-2">
            {customizations.map(custom => {
              const option = allOptions.find(o => o.id === custom.type);
              return (
                <div
                  key={custom.id}
                  className="flex items-center justify-between bg-white rounded-lg p-3 border border-blue-200"
                >
                  <div className="flex-1">
                    <div className="font-medium text-gray-900">{option?.name || custom.type}</div>
                    <div className="text-sm text-gray-500">{option?.impact}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`px-2 py-1 text-xs font-medium rounded-full ${getComplexityColor(custom.complexity)}`}>
                      {custom.complexity}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeCustomization(custom.id)}
                      className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Customization Categories */}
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
                  {category.options.map(option => {
                    const isSelected = customizations.some(c => c.type === option.id);
                    return (
                      <div
                        key={option.id}
                        className={`p-4 rounded-lg border-2 ${
                          isSelected
                            ? 'border-primary-500 bg-primary-50'
                            : 'border-gray-200 hover:border-gray-300'
                        }`}
                      >
                        <div className="flex items-start justify-between">
                          <div className="flex-1">
                            <div className="font-medium text-gray-900">{option.name}</div>
                            <div className="text-sm text-gray-500 mt-1">{option.description}</div>
                            <div className="text-sm text-amber-700 mt-2">
                              <strong>Impact:</strong> {option.impact}
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-1 text-xs font-medium rounded-full ${getComplexityColor(option.complexity)}`}>
                              {option.complexity}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                isSelected
                                  ? removeCustomization(customizations.find(c => c.type === option.id)!.id)
                                  : addCustomization(option.id, option.complexity)
                              }
                              className={`p-2 rounded-lg transition-colors ${
                                isSelected
                                  ? 'bg-primary-500 text-white hover:bg-primary-600'
                                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                              }`}
                            >
                              {isSelected ? <Trash2 className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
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
          Review AI Estimate →
        </button>
      </div>
    </div>
  );
}

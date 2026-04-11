# Bank-Side Workflows - User Guide

## Overview

The RFP Pricing Platform provides bank users with comprehensive workflows for:
1. **AI Project Estimation** - Generate cost estimates with AI assistance
2. **RFP Publishing** - Send requirements to suppliers and collect quotes
3. **Vendor Comparison** - Compare and assess supplier proposals
4. **Benchmark Explorer** - Compare against historical project data

## AI Project Estimation

### Access
- Go to **Projects** → Select a project → Click **"AI Estimation"** button

### Workflow Steps

#### Step 1: Project Scope
- **What are you launching?** Select your project type:
  - Credit Card Issuance
  - Digital Wallet
  - Payment Gateway
  - Mobile Banking
  - Core Banking
  - Card Processing

- **Primary Objective:**
  - New Market Entry
  - Replace Legacy System
  - Add New Features
  - Compliance Requirement

- **Target Timeline:** When do you plan to launch?

#### Step 2: Volume Metrics
Enter expected volumes to help determine infrastructure needs:

- **Cards/Accounts:** Expected number of cards or accounts
- **Countries:** Number of countries to operate in
- **Transactions/Day:** Peak daily transaction volume

The system will show warnings if values are outside typical ranges.

#### Step 3: Required Features
Select features needed for your project, grouped by category:

- **Card Management:** Card issuance, PIN management, activation, etc.
- **Security & Fraud:** Fraud detection, 3D Secure, biometrics, etc.
- **Payments:** Contactless, mobile wallets, QR codes, etc.
- **Customer Experience:** Mobile app, web portal, support tools, etc.

Click **"Select Popular"** to quickly select commonly used features.

#### Step 4: Customizations
Add any specialized requirements:

- **Branding & Design:** Custom card art, white-label app, custom UI themes
- **System Integrations:** Core banking, payment networks, CRM
- **Advanced Features:** Instant issuance, virtual cards, biometric cards
- **Compliance:** PCI DSS Level 1, multi-region compliance, enhanced KYC

Each customization shows its:
- **Complexity Level:** Low, Medium, or High
- **Impact:** How it affects cost and timeline

#### Step 5: Review AI Estimate
Review your AI-generated estimate:

- **Cost Summary:** Expected, best case, and worst case costs
- **Risk Assessment:** Risk factors identified by the AI
- **Cost Breakdown:** Hardware, software, integration, project management
- **Timeline & Team:** Estimated duration and team size needed
- **Confidence Level:** How confident the AI is in this estimate

Click **"Refresh Estimate"** to regenerate if you make changes.

#### Step 6: Save Baseline
- Name your baseline estimate
- Add optional description and notes
- Choose:
  - **Save as Draft:** Save for later, no approval needed
  - **Save & Submit for Approval:** Submit to technical architect for review

### Approval Workflow

Baselines require two-stage approval:

1. **Technical Review** (by Technical Architect)
   - Reviews technical feasibility
   - Validates assumptions
   - Can approve, reject, or request changes

2. **Executive Approval** (by Bank Executive)
   - Reviews business case
   - Validates budget alignment
   - Final approval to proceed

## RFP Publishing

### Access
- Go to **Projects** → Select a project → Click **"Publish RFP"** button

### Workflow Steps

#### Step 1: RFP Content
Fill in your RFP document sections:

- **Title:** Clear, descriptive title for your RFP
- **Cover Letter:** Introduction to your organization
- **Requirements Summary:** High-level overview
- **Scope of Work:** Detailed work description
- **Technical Requirements:** Architecture, security, performance specs
- **Compliance Requirements:** PCI DSS, GDPR, local regulations
- **Pricing Requirements:** Pricing model, payment terms
- **Evaluation Criteria:** How proposals will be scored
- **Timeline:** Expected project phases and milestones
- **Terms & Conditions:** Contract terms, warranties, liabilities

**Tip:** Click **"Insert Template"** for evaluation criteria to use a standard template.

#### Step 2: Suppliers & Documents
- **Select Suppliers:** Choose suppliers to invite
- **Add Documents:** Upload RFP documents (PDF, DOCX, XLSX)

#### Step 3: Review & Publish
- **Proposal Deadline:** When suppliers must respond
- **Questions Deadline:** Deadline for supplier questions
- **Decision Date:** When you'll make a decision
- **Budget Visibility:** Show/hide budget from suppliers
  - Hidden: No budget information
  - Range: Show budget range (±10%)
  - Exact: Show exact budget

Click **"Publish RFP"** to send invitations.

## Vendor Comparison

### Access
- Go to **Projects** → Select a project with quotations → Click **"Compare Vendors"**

### Features

#### Side-by-Side Comparison
View all quotations in a comparison table:
- Total price, subtotal, margin
- Technical, Commercial, Risk scores
- Overall score with color coding:
  - 🟢 Green: 80-100 (Excellent)
  - 🟡 Yellow: 60-79 (Good)
  - 🔴 Red: Below 60 (Poor)

#### Assessment Scoring
For each quotation, assess:
- **Technical Score (0-100):** Solution architecture, technology stack
- **Commercial Score (0-100):** Pricing, terms, SLA
- **Risk Score (0-100):** Implementation risk, vendor stability
- **Overall Score:** Auto-calculated (40% technical + 40% commercial - 20% risk)

Add:
- Strengths (what they do well)
- Weaknesses (areas of concern)
- Risks (potential issues)
- Recommendations (your assessment)
- Internal notes

Click **"Rank Vendors"** to sort quotations by overall score.

#### Vendor Selection
Once assessments are complete:
1. Click **"Rank Vendors"** to calculate rankings
2. Review ranked list
3. Click **"Select"** on the top-ranked vendor
4. Provide justification
5. Vendor is recorded and project moves to contract phase

## Benchmark Explorer

### Access
- Go to **Benchmarks** in main navigation

### Features

#### Cost Statistics by Type
View average costs for each project type:
- Credit Card Issuance
- Digital Wallet
- Payment Gateway
- Mobile Banking
- Core Banking
- Card Processing

Statistics shown:
- Count of projects
- Minimum cost
- Maximum cost
- Average cost
- Median cost

#### Search & Filter
Find comparable projects:
- Filter by project type
- Filter by region
- Set cost range (min/max)

#### Project Comparison
Compare your project against benchmarks:
- See where your cost falls (percentile)
- Compare to average and median
- View cost distribution chart

Color coding:
- 🟢 Below 25th percentile (very competitive)
- 🟡 25th-75th percentile (competitive)
- 🔴 Above 75th percentile (expensive)

#### Saved Benchmarks
Save useful benchmarks for quick reference:
- Click bookmark icon on any baseline
- Add custom name and description
- Access quickly from saved list

## Tips & Best Practices

### Estimation
1. **Be specific with volumes:** More accurate data = better estimates
2. **Select all relevant features:** Don't skip to save time
3. **Review risk factors:** Address them in planning
4. **Get approval early:** Submit baseline before detailed planning

### RFP Publishing
1. **Write clear requirements:** Vague requirements lead to poor quotes
2. **Allow sufficient time:** Give suppliers adequate time (4-6 weeks minimum)
3. **Be transparent with budget:** Share budget range to get realistic proposals
4. **Include evaluation criteria:** Suppliers need to know how they'll be judged

### Vendor Comparison
1. **Assess consistently:** Use same criteria for all vendors
2. **Document your reasoning:** Notes help justify decisions
3. **Check references:** Don't rely only on scores
4. **Consider total value:** Lowest price isn't always best

### Benchmarks
1. **Use relevant filters:** Compare similar projects only
2. **Consider inflation:** Older projects may have different costs
3. **Account for scope:** Larger projects cost more, not less
4. **Save good references:** Build your reference library over time

## Getting Help

- **Documentation:** Check `/docs` for technical guides
- **Support:** Contact admin for system issues
- **Training:** Request training for new workflows

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Cmd/Ctrl + K` | Quick navigation |
| `Cmd/Ctrl + S` | Save draft |
| `Cmd/Ctrl + Enter` | Submit form |
| `Esc` | Cancel/Close modal |
| `Arrow Keys` | Navigate lists |
| `Tab` | Next field |
| `Shift + Tab` | Previous field |

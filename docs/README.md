# POS Next Documentation

Welcome to the POS Next documentation directory. This folder contains comprehensive guides for developers and contributors.

## 📚 Available Documentation

### Deployment
- **[DEPLOYMENT.md](DEPLOYMENT.md)** - Replicate the versioned POS Next implementation in another ERPNext site
  - Installation and migration hooks
  - Deployment commands and post-deployment checks
  - Site-specific configuration and data that must not be copied

### User Guides
- **[LOCALIZATION.md](LOCALIZATION.md)** - Language settings guide
  - Configuring allowed languages
  - Using the language switcher
  - Available languages
  - Troubleshooting

- **[Wallet-Loyalty-User-Guide.md](Wallet-Loyalty-User-Guide.md)** - Wallet and loyalty system user guide

- **[OFFERS_AND_PROMOTIONS.md](OFFERS_AND_PROMOTIONS.md)** - Offers and promotions system
  - Pricing Rules and Promotional Schemes integration
  - Mixed Conditions configuration
  - Frontend architecture (stores, flow)
  - Backend API reference
  - Troubleshooting guide

### Architecture
- **[ERPNext Permission Matrix Skill](skills/erpnext-permission-matrix/SKILL.md)** - Reusable checklist for additive `Custom DocPerm` synchronization, installation hooks, and regression verification.
- **[DGII payment classification](DGII_PAYMENT_CLASSIFICATION.md)** - Payment sources, per-method mapping, and the coordinated 607 reader contract.
- **[POS supplier payments](POS_SUPPLIER_PAYMENTS.md)** - Standard ERPNext payments against supplier invoices and shift cash reconciliation.

- **[STARTUP_SEQUENCE.md](STARTUP_SEQUENCE.md)** - Application initialization flow
  - PWA service worker registration
  - Parallel authentication (CSRF + User)
  - Bootstrap data preloading
  - Performance optimizations
  - Offline worker integration

- **[OFFLINE_SYNC.md](OFFLINE_SYNC.md)** - Offline invoice synchronization system
  - Architecture overview
  - Deduplication mechanism (offline_id)
  - Data flow diagrams
  - API reference
  - IndexedDB schema
  - Troubleshooting guide

- **[PRICING_AND_SUBMISSION.md](PRICING_AND_SUBMISSION.md)** - Pricing and invoice submission flow
  - Rate vs Price List Rate concepts
  - Tax modes (inclusive/exclusive)
  - Discount handling (item-level and cart-level)
  - Frontend and backend function reference
  - Offline mode pricing
  - Pricing rules integration
  - Troubleshooting guide

### Version Control
- **[VERSION_CONTROL.md](VERSION_CONTROL.md)** - Complete guide to the version control system
  - Architecture overview
  - Version types and strategies
  - Build process details
  - Release procedures
  - API reference
  - Troubleshooting

- **[QUICKSTART_VERSION.md](QUICKSTART_VERSION.md)** - Quick reference for version management
  - Common commands
  - Quick workflows
  - File locations
  - Troubleshooting tips

## 🚀 Quick Links

### For Developers

**Check current version:**
```bash
cd /home/ubuntu/frappe-bench
bench --site nexus.local execute pos_next.utils.get_app_version
```

**Bump version:**
```bash
cd /home/ubuntu/frappe-bench/apps/pos_next
./scripts/version-bump.sh patch  # or minor/major
```

**Build frontend:**
```bash
cd POS
yarn build
```

### For Contributors

- See [VERSION_CONTROL.md](VERSION_CONTROL.md) for release process
- See [QUICKSTART_VERSION.md](QUICKSTART_VERSION.md) for common tasks

## 📝 Documentation Structure

```
docs/
├── README.md                        # This file
├── DEPLOYMENT.md                    # Installation, migration, and site replication guide
├── DGII_PAYMENT_CLASSIFICATION.md   # POS payment mapping and DGII 607 integration contract
├── POS_SUPPLIER_PAYMENTS.md         # Supplier payments from POS and accounting/reconciliation behavior
├── LOCALIZATION.md                  # Language settings user guide
├── OFFERS_AND_PROMOTIONS.md         # Offers and promotions system
├── OFFLINE_SYNC.md                  # Offline invoice sync system
├── PRICING_AND_SUBMISSION.md        # Pricing and invoice submission flow
├── STARTUP_SEQUENCE.md              # Application initialization flow
├── VERSION_CONTROL.md               # Comprehensive version control guide
├── QUICKSTART_VERSION.md            # Quick reference guide
├── Wallet-System-Technical-Guide.md # Wallet system technical docs
└── Wallet-Loyalty-User-Guide.md     # Wallet and loyalty user guide
```

## 🔗 External Resources

- [POS Next Repository](https://github.com/your-org/pos_next)
- [ERPNext Documentation](https://docs.erpnext.com)
- [Frappe Framework Documentation](https://frappeframework.com/docs)
- [Vite Documentation](https://vitejs.dev)

## 📧 Support

For questions or issues:
- Open an issue on GitHub
- Contact: support@brainwise.me

## 🤝 Contributing

When adding new documentation:
1. Place `.md` files in this `docs/` folder
2. Update this README with links to new docs
3. Follow the existing documentation style
4. Include code examples where appropriate
5. Add troubleshooting sections

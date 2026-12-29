# POS Next

<div align="center">

![POS Next Banner](docs/screenshots/01-main-dashboard.png)

**A modern, lightning-fast Point of Sale system for ERPNext**

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL%203.0-blue.svg)](LICENSE)
[![Frappe Version](https://img.shields.io/badge/Frappe-v15+-orange.svg)](https://github.com/frappe/frappe)
[![ERPNext Version](https://img.shields.io/badge/ERPNext-v15+-green.svg)](https://github.com/frappe/erpnext)

[Features](#-features) • [Installation](#-installation) • [Quick Start](#-quick-start) • [Demo](#-demo) • [Documentation](#-documentation)

</div>

---

## Branches

| Branch | Stability | Purpose |
|--------|-----------|---------|
| [`version-15`](https://github.com/BrainWise-DEV/POSNext/tree/version-15) | **Stable** | Production-ready release for Frappe/ERPNext v15 |
| [`develop`](https://github.com/BrainWise-DEV/POSNext/tree/develop) | **Unstable** | Active development — may contain breaking changes |

> For production use, always install from the `version-15` branch.

---

## 🎯 Why POS Next?

POS Next is a **complete rewrite** of the ERPNext POS system, built from the ground up with modern technologies to deliver:

- ⚡ **Blazing Fast Performance** - Vue 3 + Vite for instant load times
- 🔄 **True Offline Support** - Keep selling even when your internet drops
- 💎 **Modern UI/UX** - Clean, intuitive interface your staff will love
- 🎁 **Advanced Promotions** - Full-featured offers, coupons, and gift cards
- 💰 **Smart Payments** - Multiple payment methods, partial payments, split bills
- 📊 **Real-time Insights** - Live shift tracking and instant reports

## 📸 See It In Action

### Complete Sales Cycle

![Sales Cycle Demo](docs/screenshots/sales-cycle.gif)

## 📞 Support & Community

- 🐛 **Bug Reports**: [GitHub Issues](https://github.com/BrainWise-DEV/pos_next/issues)
- 💬 **Discussions**: [GitHub Discussions](https://github.com/BrainWise-DEV/pos_next/discussions)
- 📖 **Forum**: [Frappe Community](https://discuss.frappe.io/)
- 📱 **Telegram Group**: [Join our community](https://t.me/+J2WHnNKCn8ZhOWQ0) - Get help, share ideas, and connect with other users
- 📧 **Email**: support@brainwise.me

### Key Features

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/02-cart-with-items.png" alt="Shopping Cart"/>
      <p align="center"><b>Intuitive Shopping Cart</b><br/>Add items instantly with barcode scanning or search</p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/04-payment-dialog.png" alt="Payment Processing"/>
      <p align="center"><b>Smart Payment Processing</b><br/>Multiple payment methods, quick amounts, partial payments</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/03-offers-dialog.png" alt="Promotional Offers"/>
      <p align="center"><b>Promotional Schemes</b><br/>Buy X Get Y, discounts, bundle offers, and more</p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/06-settings.png" alt="Settings"/>
      <p align="center"><b>Comprehensive Settings</b><br/>Flexible configuration for every business need</p>
    </td>
  </tr>
</table>

## ✨ Features

### Core Functionality

- 🚀 **Modern Tech Stack**
  - Vue 3 with Composition API
  - Vite for lightning-fast builds
  - Tailwind CSS for beautiful UI
  - TypeScript-ready architecture

- 🔄 **Offline-First Architecture**
  - IndexedDB for local data caching
  - Background sync when online
  - Web Workers for smooth performance
  - Service Worker for true PWA support

- 💰 **Advanced Payment Options**
  - Multiple payment methods per transaction
  - Partial payments with tracking
  - Quick amount buttons for faster checkout
  - Change calculation and write-off
  - Credit sale support with approval

- 🎁 **Promotional Engine**
  - **Coupons**: Percentage, fixed amount, free items
  - **Promotional Schemes**: Buy X Get Y, tiered discounts
  - **Gift Cards**: Full gift card management
  - Auto-apply eligible offers
  - Stack multiple promotions

- 💱 **Multi-Currency Support**
  - Proper currency symbols (E£, ر.س, د.إ, $, €, £)
  - Real-time exchange rates
  - Currency-specific formatting

- 💾 **Draft Invoices (Hold Orders)**
  - Save incomplete transactions
  - Resume from any device
  - Automatic cleanup
  - Badge count indicator

- 🔄 **Returns Management**
  - Quick return invoice processing
  - Partial or full returns
  - Auto-credit note generation
  - Stock adjustment

- 💼 **Shift Management**
  - Open/close shift workflow
  - Live shift timer in navbar
  - Shift-wise sales reports
  - Cash reconciliation

- 🔍 **Smart Search**
  - Real-time item search
  - Barcode scanning support
  - Item group filtering
  - Keyboard shortcuts (F4, F8, F9)

- 📱 **Responsive Design**
  - Desktop optimized
  - Tablet friendly
  - Touch-screen ready
  - Grid and list views

### Technical Features

- 🔥 **Performance Optimized**
  - Virtual scrolling for large inventories
  - Lazy loading components
  - Debounced search
  - Optimistic UI updates

- 🔒 **Enterprise Ready**
  - Role-based permissions
  - Audit trail logging
  - Multi-warehouse support
  - Tax compliance ready

- 🌐 **Internationalization**
  - RTL support ready
  - Multi-language capable
  - Regional formats

## 📋 Prerequisites

- **Frappe Framework** version 15 or higher
- **ERPNext** version 15 or higher
- Modern browser (Chrome, Firefox, Safari, Edge)

## 🚀 Installation

### Fresh Installation

```bash
# Navigate to your bench
cd ~/frappe-bench

# Get the app from GitHub
bench get-app https://github.com/BrainWise-DEV/pos_next.git --branch version-15

# Install on your site
bench --site [your-site-name] install-app pos_next

# Run migrations
bench --site [your-site-name] migrate

# Build assets
bench build --app pos_next

# Restart (production only)
bench restart
```

### Bootstrap dependencies (recommended helper)

After `pos_next` is on the bench (`bench get-app ...`), you can ensure required and optional apps on a site with:

```bash
# Always ensures erpnext (version-15), then installs pos_next on the site
bench bootstrap --site [your-site-name]

# Also get/install posnext_promotions from the public Promotions repo
bench bootstrap --site [your-site-name] --with-posnext-promotions
```

| App | Behavior |
|-----|----------|
| `erpnext` | **Required** — always fetched (`version-15`) and installed if missing |
| `posnext_promotions` | **Optional** — only with `--with-posnext-promotions` (repo: `https://github.com/BrainWise-DEV/Promotions.git`, branch `main`) |
| `pos_next` | Always installed on the site if missing (skipped if already installed) |

Apps already present on the bench or site are skipped with a clear message. Bootstrap does not replace `migrate`, `build`, or `restart`.

### Development Setup

```bash
# Get app in dev mode
cd ~/frappe-bench
bench get-app /path/to/pos_next

# Install frontend dependencies
cd apps/pos_next/POS
npm install

# Run dev server with hot reload
npm run dev

# In another terminal, start Frappe
bench start
```

## 🔄 Updating

Already have POS Next? Update to the latest version:

```bash
cd ~/frappe-bench/apps/pos_next
git pull origin version-15
cd ../..

# Apply updates
bench --site [your-site-name] migrate
bench build --app pos_next
bench --site [your-site-name] clear-cache

# Restart (production only - skip if using bench start)
bench restart
```

## 🎯 Quick Start

### 1. Setup POS Profile

Navigate to: **Retail > POS Profile > New**

Configure:
- Company and Warehouse
- Price List and Currency
- Payment Methods (Cash, Card, etc.)
- Default Customer (Walk-In)

### 2. Access POS

Visit: `https://your-site.com/pos` or `http://localhost:8000/pos`

### 3. Make Your First Sale

1. **Search Items** - Press `F4` or scan barcode
2. **Add to Cart** - Click items or use auto-add mode
3. **Select Customer** - Press `F8` (optional)
4. **Apply Offers** - Green button shows available offers
5. **Checkout** - Press `F9`, select payment method
6. **Print** - Receipt prints automatically

### Optional: Online Payment Gateways

POS Next can use the standard ERPNext `Payment Request` flow when the optional `payments` app is installed. Configure the provider credentials and an active `Payment Gateway Account` for the POS company, with a Bank/Cash account and the same currency as the POS Profile. Map that account to exactly one enabled `Mode of Payment`; when `dgii_encf` is installed, configure its canonical DGII classification there as well. Accounts that can provide a checkout link appear automatically in the payment dialog. Installing `payments` alone does not configure a provider or its credentials.

When a cashier selects a gateway, POS Next submits the Sales Invoice as an outstanding receivable, creates a native Payment Request, and opens its checkout link. The invoice remains unpaid until the provider confirms the payment through its normal callback; ERPNext then records the resulting payment. Gateway checkout is online-only and is not offered for returns, debit notes, mixed tenders, or write-offs.

### Optional: Create Promotional Offers

**POS Offer**: `POS Next > POS Offer > New`
**POS Coupon**: `POS Next > POS Coupon > New`

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `F4` | Search items |
| `F8` | Search customers |
| `F9` | Proceed to checkout |
| `Ctrl+S` | Save draft (hold order) |
| `Esc` | Close dialog |

## 🎨 Feature Highlights

### Offline Mode

Never lose a sale! POS Next works seamlessly even without internet:
- All item data cached locally
- Stock levels synced in background
- Invoices saved and uploaded when online
- Visual indicator shows connection status

### Smart Offers Engine

Maximize revenue with sophisticated promotions:
- **Buy 2 Get 1 Free** - Product-based offers
- **Spend $100, Get 10% Off** - Value-based discounts
- **Seasonal Coupons** - Time-limited promotions
- **Free Shipping** - Threshold-based benefits

### Shift Management

Complete shift lifecycle:
- Open shift to start selling
- Live timer shows shift duration
- Close shift for reconciliation
- Detailed shift reports with cash movements

## 💱 Currency Support

Display prices in proper local format:
- **Egypt**: E£ (EGP)
- **Saudi Arabia**: ر.س (SAR)
- **UAE**: د.إ (AED)
- **US**: $ (USD)
- **Europe**: € (EUR)
- **UK**: £ (GBP)
- And many more...

## 🔧 Configuration

### Stock Settings

- **Warehouse Selection**: Choose active warehouse
- **Negative Stock**: Allow overselling
- **Auto Sync**: Background stock updates
- **Stock Policy**: Validation rules

### Pricing & Discounts

- **Tax Inclusive**: Prices include tax
- **Max Discount**: Item-level limits
- **Additional Discount**: Invoice-level
- **Rounded Totals**: Exact or rounded

### Sales Operations

- **Credit Sales**: Allow payment terms
- **Partial Payments**: Split over multiple methods
- **Returns**: Enable return processing
- **Write-off**: Small change amounts
- **Silent Print**: Auto-print receipts

## 🛠️ Troubleshooting

### Items Not Loading

**Check:**
1. Items exist in selected warehouse
2. Price list has item prices defined
3. POS Profile warehouse setting
4. Browser console for errors

**Solution:** Clear cache and reload
```bash
bench --site [your-site-name] clear-cache
```

### Offline Mode Not Working

**Check:**
1. Service Worker registered
2. IndexedDB enabled in browser
3. Sufficient storage available

**Solution:** Check browser console, ensure HTTPS (required for Service Workers)

### Close Shift Not Working

**Status:** Fixed in v1.6.0+

**Solution:** Update to latest version

## 🏗️ Build for Production

```bash
cd apps/pos_next/POS
npm run build
bench build --app pos_next
bench restart
```

## 🔌 API Reference

### Get Available Offers

```python
frappe.call({
    method: 'pos_next.api.offers.get_offers',
    args: {
        pos_profile: 'Main POS',
        customer: 'CUST-00001'
    },
    callback: (r) => console.log(r.message)
})
```

### Validate Coupon

```python
frappe.call({
    method: 'pos_next.api.offers.validate_coupon',
    args: {
        coupon_code: 'SUMMER2024',
        customer: 'CUST-00001',
        company: 'My Company',
        grand_total: 1000
    },
    callback: (r) => console.log(r.message)
})
```

### Create Invoice

```python
frappe.call({
    method: 'pos_next.api.invoices.create_invoice',
    args: {
        invoice_data: {
            customer: 'CUST-00001',
            items: [
                { item_code: 'ITEM-001', qty: 2, rate: 100 }
            ],
            payments: [
                { mode_of_payment: 'Cash', amount: 200 }
            ]
        }
    },
    callback: (r) => console.log(r.message)
})
```

## 🤝 Contributing

We welcome contributions! Here's how:

1. **Fork** the repository
2. **Create** a feature branch: `git checkout -b feature/amazing-feature`
3. **Install** pre-commit hooks: `cd apps/pos_next && pre-commit install`
4. **Make** your changes
5. **Test** thoroughly
6. **Commit** with clear messages
7. **Push** to your fork
8. **Open** a Pull Request

### Code Quality

We use automated tools to maintain code quality:
- **Python**: ruff, pyupgrade
- **JavaScript**: eslint, prettier
- **Git**: pre-commit hooks

## 📄 License

AGPL-3.0 License - See [LICENSE](LICENSE) file for details

This means you can:
- ✅ Use commercially
- ✅ Modify
- ✅ Distribute
- ✅ Use privately

You must:
- 📋 Disclose source
- 📋 Include license
- 📋 State changes
- 📋 Share alike

## 🙏 Credits & Technology

Built with amazing open-source technologies:

- [Frappe Framework](https://frappeframework.com/) - Full-stack web framework
- [ERPNext](https://erpnext.com/) - Open-source ERP
- [Vue.js 3](https://vuejs.org/) - Progressive JavaScript framework
- [Vite](https://vitejs.dev/) - Next-generation frontend tooling
- [Tailwind CSS](https://tailwindcss.com/) - Utility-first CSS framework
- [Heroicons](https://heroicons.com/) - Beautiful hand-crafted SVG icons

## 📝 Changelog

### v1.6.1 (Latest)
- Enhanced partial payments with overdue status tracking
- Major backend refactoring for better maintainability
- Performance improvements

### v1.6.0
- ✨ Implemented free items support for promotional offers
- 🐛 Fixed tax-inclusive calculation preventing tax being treated as discount
- 🔧 Improved promotional scheme handling

### v1.0.0
- 🎉 Initial release
- ✨ Modern Vue 3 interface
- 🔄 Offline-first architecture
- 💰 Multi-currency support
- 🎁 Coupon and offer system
- 💾 Draft invoice management

## 🎯 Roadmap

Coming soon:

- [ ] 🍽️ **Restaurant Mode** - Table management, kitchen display
- [ ] 📱 **Mobile App** - Native iOS and Android apps
- [ ] 📊 **Advanced Analytics** - Sales insights, trends, forecasting
- [ ] 🎯 **Loyalty Program** - Points, rewards, membership tiers
- [ ] 📦 **Quick Restock** - Low stock alerts, auto-ordering
- [ ] 🖨️ **Receipt Customization** - Custom templates, branding
- [ ] 🔗 **Integration Hub** - Payment gateways, accounting software
- [ ] 👥 **Customer Display** - Facing display for customers

---

<div align="center">

**Made with ❤️ by [BrainWise](https://nexus.brainwise.me)**

⭐ Star us on GitHub — it motivates us a lot!

[Report Bug](https://github.com/BrainWise-DEV/pos_next/issues) • [Request Feature](https://github.com/BrainWise-DEV/pos_next/issues) • [Documentation](https://github.com/BrainWise-DEV/pos_next/wiki)

</div>

## Integración e-CF con `dgii_encf`

La emisión electrónica requiere que `dgii_encf` esté instalada como app opcional en el mismo sitio Frappe. POSNext conserva la interfaz de caja, la creación de `Sales Invoice`, el perfil y la experiencia local de clientes/padrón; la secuencia, tipos permitidos, validación fiscal, referencias de notas, XML, firma, transmisión, estado DGII, QR y clasificación fiscal del pago son responsabilidad de `dgii_encf`.

El backend de POSNext llama la API Python versionada `dgii_encf.dgii_encf.api.v1`; no consulta ni modifica `ECF Sequence` o `ECF Document` por su cuenta. Las capacidades informan tipo disponible y vigencia, no reservan ni exponen el próximo e-NCF. La factura conserva el flujo nativo de ERPNext y el hook fiscal de `dgii_encf` genera el comprobante una sola vez. Si `dgii_encf` falta o su API no está disponible, las funciones generales de POS siguen operando, pero no se emite e-CF; no se debe eludir el control ni escribir el e-NCF directamente.

Para actualizar un sitio con ambas apps, despliega primero `dgii_encf` y después una versión compatible de POSNext; compila los assets POSNext tras cambiar su interfaz. Ambas apps deben usar el mismo contrato API v1. Ninguna prueba de integración debe consumir secuencias reales ni transmitir e-CF a DGII.

## Localización y formatos de impresión

POS Next permite seleccionar el idioma de la interfaz desde el selector de idioma. La preferencia se guarda en el navegador. El recibo generado localmente por el frontend usa esa preferencia y recurre al idioma de Frappe y finalmente al inglés si no existe; los formatos de impresión del servidor incluidos por POS Next tienen sus etiquetas principales escritas directamente en español para que no dependan del catálogo de traducciones de Frappe.

### Español y formato dominicano

- Español está identificado como `es` y usa el locale `es-DO` para formatear números y moneda.
- Los importes se muestran con coma para los millares y punto para los decimales; por ejemplo, `1,234.50`.
- Las traducciones de la interfaz se mantienen en `pos_next/translations/es.csv`. Los nombres y etiquetas de los DocTypes propios y las cadenas de los formatos de impresión también se incluyen en la cobertura de traducción.
- Para traducir una cadena nueva, añade su texto original y traducción al catálogo español; conserva exactamente los marcadores, etiquetas HTML y saltos de línea que use la cadena original.

### Documentos y métodos de impresión

La aplicación incluye estos formatos estándar:

| Formato | Documento | Uso |
| --- | --- | --- |
| `POS Next Receipt` | `Sales Invoice` | Recibo de venta del POS. |
| `POS Next EOD Report` | `POS Closing Shift` | Reporte de cierre de turno. |

Las facturas sincronizadas se pueden imprimir con la vista de impresión de Frappe; las facturas locales o pendientes de sincronización usan una plantilla de recibo integrada en el frontend. Al abrir el diálogo de impresión, POS Next establece el título del documento con el e-NCF existente; si no hay uno, usa el nombre interno de la factura. Al guardar como PDF desde el navegador, ese título se propone como nombre del archivo; no cambia el nombre ERPNext ni el contenido fiscal impreso. La consulta del e-NCF se delega a la API de `dgii_encf` y, si no está disponible, se usa el nombre interno. Las etiquetas del recibo local tienen traducción española independiente del catálogo asíncrono de POS; el nombre del artículo, el cliente y otros datos del negocio se imprimen tal como fueron guardados. Los formatos del servidor `POS Next Receipt` y `POS Next EOD Report` mantienen sus etiquetas en español directamente en las plantillas, incluidas las formas de pago comunes. Por tanto, las etiquetas integradas en esos dos formatos permanecen en español aunque Frappe Desk esté en otro idioma; `es-DO` controla el formato numérico del POS, no cambia esas etiquetas estáticas.

El reporte EOD ya no consulta un campo `address` inexistente en `POS Profile`, lo cual evita el error SQL que impedía renderizarlo. POS Next envía el cierre al servidor antes de intentar imprimir; si falla la impresión, revisa el documento `POS Closing Shift` antes de volver a cerrar el turno. La impresión silenciosa envía el HTML a QZ Tray. Para el cierre, si falla la impresión silenciosa, se puede reintentar o abrir el diálogo de impresión estándar del navegador.

Los formatos de servidor incluidos actualmente imprimen sus etiquetas en español fijo; el parámetro `_lang` no las vuelve multilingües porque esas etiquetas están escritas directamente en el HTML. Los métodos de pago comunes (`Cash`, `Card`, `Credit Card`, `Debit Card`, `Bank Transfer` y `Wallet`) tienen equivalentes en español; otros nombres de métodos se muestran tal como están configurados.

### Archivos responsables

- `pos_next/pos_next/print_format/pos_next_receipt/pos_next_receipt.json` y `pos_next/pos_next/print_format/pos_next_eod_report/pos_next_eod_report.json`: HTML de los formatos de servidor con etiquetas en español y montos con dos decimales y separador de miles.
- `pos_next/install.py`: vuelve a cargar los formatos durante instalación/migración y sincroniza su HTML con los registros del sitio.
- `POS/src/utils/printLanguage.js` y `POS/src/utils/printInvoice.js`: resuelven el idioma de impresión y traducen las etiquetas del recibo generado por el frontend, incluso cuando aún no cargó el catálogo de POS.
- `POS/src/utils/printEod.js`: prepara tanto la impresión QZ como la vista de impresión del navegador para el cierre.
- `pos_next/test_es_translations.py`: comprueba traducciones, etiquetas de los formatos y reglas de formato numérico.

La impresión silenciosa requiere que QZ Tray esté instalado y ejecutándose en el equipo del navegador, y que el certificado de QZ esté configurado en POS Next. Los errores `QZ Certificate Missing`, `QZ Tray is not available` o las conexiones WebSocket fallidas a `localhost` indican que no se pudo iniciar la impresión silenciosa; no son por sí solos un error al guardar el cierre ni una falla de traducción. El diálogo del navegador no requiere QZ Tray, aunque sí que el navegador permita abrir ventanas emergentes.

### Aplicar cambios en un sitio

Desde el directorio de Bench, ejecuta la migración para sincronizar los formatos de impresión de la aplicación; después compila los assets del frontend para desplegar los cambios del recibo local y del POS:

```bash
bench --site <sitio> migrate
bench build --app pos_next
```

`after_install` y `after_migrate` recargan `POS Next Receipt` y `POS Next EOD Report` desde la aplicación y copian explícitamente su HTML a los registros `Print Format` del sitio. Esto mantiene el HTML instalado alineado con los JSON del repositorio, pero también sobrescribe cualquier edición manual de la plantilla HTML de esos dos formatos al instalar o migrar. Durante la instalación y la migración se asigna `POS Next Receipt` como formato predeterminado únicamente a los perfiles que todavía no tienen uno.

Después de desplegar, recarga POS Next en el navegador (si es necesario, con una recarga completa) y verifica el idioma de la interfaz, el formato asignado al perfil POS, una factura y un cierre de prueba. Para confirmar que el sitio recibió el HTML actualizado, abre los formatos `POS Next Receipt` y `POS Next EOD Report` en Frappe y revisa sus etiquetas o prueba la vista de impresión.

### Pruebas de traducción

Desde la raíz del repositorio, ejecuta las pruebas de cobertura y consistencia de los catálogos español y árabe:

```bash
python3 -m unittest pos_next.test_es_translations pos_next.test_ar_translations
```

Estas pruebas comprueban las claves de interfaz, etiquetas de documentos, cadenas de los formatos, marcadores, etiquetas españolas forzadas y formato de importes. No validan la calidad editorial de cada traducción ni sustituyen una prueba de impresión en el sitio y equipo de destino.

## Permisos y selección de perfiles POS

### Permisos de roles POS Next

POS Next conserva los permisos estándar de ERPNext al añadir sus reglas `Custom DocPerm`. Frappe construye la metadata de permisos desde las filas personalizadas de un DocType; si la app importa solo su fila POS Next, la interfaz puede dejar de recibir las filas estándar aunque permanezcan en `DocPerm`. Esto hizo que `Journal Entry` mostrara únicamente `Nexus POS Manager` sin `create`, ocultando **Agregar Asiento contable** pese a que `Accounts Manager` tenía permiso estándar de creación.

La sincronización actual está en `pos_next/permission_sync.py`: combina las reglas de la app con la matriz estándar y guarda las filas estándar faltantes como permisos administrados con prefijo `pos_next_std_`. Conserva las personalizaciones del sitio, evita duplicados por DocType/rol/nivel y elimina únicamente filas administradas que ya no correspondan. No cambia la política funcional de los roles POS Next: por ejemplo, `POSNext Cashier` sigue teniendo `create: 0` para `POS Profile` e `Item` donde así lo define el fixture.

La app registra `after_sync` y `after_migrate` en `pos_next/hooks.py`. Frappe llama `after_sync` después de importar fixtures durante una instalación nueva; `after_migrate` vuelve a sincronizar al actualizar. No muevas esta operación a `after_install`: Frappe ejecuta ese hook antes de importar fixtures, por lo que las definiciones de roles de POS Next todavía pueden no existir.

La causa y el procedimiento de prevención están descritos en la [guía reusable de matriz de permisos](docs/skills/erpnext-permission-matrix/SKILL.md). Para actualizar un sitio existente, ejecuta `bench --site <sitio> migrate` desde Bench; no uses `reset-perms` global ni `DELETE` SQL como arreglo.

Para verificar la metadata efectiva de `Journal Entry` en la sesión afectada, comprueba que incluya `Accounts User` y `Accounts Manager`, además de las filas POS Next, y que `Accounts Manager` conserve `create: 1`:

```python
permissions = frappe.get_meta("Journal Entry").permissions
print([(row.role, row.create) for row in permissions])
```

La prueba de regresión de sincronización se ejecuta desde la raíz del repositorio con `python3 -m unittest pos_next.test_permission_sync`.

Antes de cambiar permisos, comprueba los roles reales y el permiso efectivo en el sitio, usando el usuario exacto de la sesión:

```python
user = "Administrator"
print("roles:", frappe.get_roles(user))
print("crear POS Profile:", frappe.has_permission("POS Profile", ptype="create", user=user))
print("crear Item:", frappe.has_permission("Item", ptype="create", user=user))
```

El nombre de una cuenta de correo no la convierte en el usuario especial `Administrator`; usa el identificador de usuario que devuelve la sesión de Frappe. Si el permiso efectivo es `True` pero el botón no aparece, revisa que navegador y sitio sean los esperados, la sesión, la vista/lista y las personalizaciones o cachés del sitio antes de atribuirlo a una regla de permisos.

La desinstalación actual limpia ciertos campos personalizados, formatos de impresión y configuraciones de perfiles, pero no elimina los roles POS Next, sus filas de `Custom DocPerm` ni sus asignaciones en `Has Role`. Si desinstalas la app y quieres retirar esos datos residuales, inspecciona primero los usuarios y permisos afectados y haz la limpieza mediante las herramientas de Frappe con alcance revisado. Evita `DELETE` directos sobre tablas de roles/permisos y `bench reset-perms`: pueden afectar a otros usuarios o restablecer permisos personalizados de todo el sitio.

### Perfiles disponibles en POS Next

El método `pos_next.api.pos_profile.get_pos_profiles` devuelve solo perfiles de POS que estén habilitados y tengan al usuario actual en la tabla hija **Users** (`POS Profile User`). Tener permiso para crear un perfil no asigna automáticamente ese perfil al usuario. Si la lista de POS Next está vacía, confirma que el perfil no esté deshabilitado y que la cuenta conectada esté añadida a **Users** en el documento `POS Profile`.

## Facturación electrónica dominicana desde POS Next

La integración de e-CF en POS Next es opcional y utiliza los campos y el flujo de `dgii_encf`. Instala y migra esa app en el sitio antes de habilitar la función. Cada factura POS enviada al servidor usa e-CF 32 (consumidor final) de forma predeterminada. En el pago también se pueden seleccionar e-CF 31 (crédito fiscal), 44 (regímenes especiales) y 45 (gubernamental) cuando exista una secuencia vigente para el tipo. Los tipos 31, 44 y 45 requieren un RNC/cédula activo verificado en el padrón; POS encuentra el cliente por su identificación o lo crea automáticamente con los datos verificados de DGII.

### Importar el listado oficial de contribuyentes

DGII no ofrece una API pública de consulta RNC. POS Next descarga el archivo oficial ZIP desde `https://dgii.gov.do/app/WebApps/Consultas/RNC/RNC_CONTRIBUYENTES.zip`, valida el CSV/TXT contenido y reemplaza el padrón local solo cuando la importación termina correctamente. La primera descarga se programa después de instalar/migrar; el scheduler revisa cada hora y, tras una descarga exitosa, actualiza el archivo cada 24 horas. El ZIP vigente queda en `sites/<sitio>/private/files/RNC_CONTRIBUYENTES.zip` y se reemplaza después de una importación correcta. Si falla la conexión, conserva el padrón y archivo anteriores y programa un reintento en una hora. El formulario **POS DGII Registry**, disponible para `System Manager`, muestra el estado, los bytes descargados, el último error y permite pausar/reanudar; cuando el servidor permite `Range`, reanuda el archivo parcial.

Si una descarga falla, un `System Manager` puede revisar el error y pulsar **Download latest DGII list** cuando la conexión esté disponible. La carga manual con **Import DGII registry** continúa disponible para archivos TXT/CSV o ZIP que no superen el límite de carga configurado por el sitio; el ZIP oficial se procesa directamente desde el directorio privado del servidor para no ampliar el límite global de `File`.

El importador admite un ZIP con miembro `.csv` o `.txt`, delimitadores comunes y codificación UTF-8/Windows. Reconoce las columnas oficiales `RNC`, `Razón Social`, `Actividad Económica`, `Fecha de inicio operaciones`, `Estado` y `Régimen de pago`; si una versión del archivo incluye nombre comercial, también lo conserva. RNC de 8 dígitos o cédulas de 10 dígitos se rellenan con cero inicial cuando la exportación numérica lo omitió. Se aceptan filas introductorias antes del encabezado. La verificación del ZIP y las filas ocurre antes del reemplazo, y la importación se ejecuta en una transacción para conservar el padrón anterior si el archivo es inválido o se pausa.

### Uso y condiciones

- ECF Settings y al menos una secuencia vigente y disponible deben existir para la empresa del perfil POS. Cada opción (31, 32, 44 o 45) queda habilitada solo si tiene una secuencia disponible.
- Para e-CF 31, 44 y 45, el cajero captura RNC/cédula y pulsa **Buscar en el padrón DGII**. Para e-CF 32, el identificador es obligatorio cuando el total alcanza RD$250,000. POS comprueba que el dato exista y esté activo en el padrón antes de enviar la factura.
- Al elegir e-CF 44, POS permite seleccionar **Poner el ITBIS en cero y mantener el precio** o **Descontar automáticamente el ITBIS incluido**. La segunda opción extrae el ITBIS calculado según las tasas configuradas en el perfil únicamente si los precios son impuestos incluidos; el resumen muestra cuánto se descontó. Ambas opciones quitan las filas de impuestos de esa factura y no modifican el perfil. El formato técnico DGII exige indicador de facturación `4` (exento) en las líneas de e-CF 44 y no admite ITBIS desglosado; DGII describe la serie 44 como operaciones exentas de ITBIS y/o ISC para beneficiarios de regímenes especiales, no como una exención universal. Confirma que la operación corresponda a una exención antes de emitirla. Consulta el [Formato e-CF v1.0 de DGII, pág. 37](https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Comprobante%20Fiscal%20Electr%C3%B3nico%20(e-CF)%20v1.0.pdf).
- POS reutiliza el cliente que ya tenga ese RNC/cédula o crea uno con nombre legal, tipo de cliente, RNC/cédula, estado DGII, actividad económica, fecha de inicio de operaciones y régimen tributario. Los datos DGII se guardan en campos personalizados de `Customer`; ERPNext recibe además su grupo y territorio obligatorios desde el perfil POS o los valores predeterminados. El aviso confirma el alta; si no se puede guardar el cliente, la venta se detiene y el error se muestra al cajero.
- El backend vuelve a validar el tipo, la secuencia y el estado del contribuyente; no permite asociar a la factura un RNC/cédula distinto del que ya tenga un cliente seleccionado.
- Al contabilizar, `dgii_encf` reserva el e-NCF y crea el documento/XML según su configuración. Este cambio no envía automáticamente el comprobante a DGII; la firma y transmisión siguen el flujo configurado por `dgii_encf`.
- Una venta e-CF 32 de bajo monto iniciada sin conexión queda pendiente y recibe número cuando se sincroniza con el servidor. Las facturas 31, 44 y 45, así como las e-CF 32 de RD$250,000 o más, requieren conexión para consultar el padrón antes de completar la venta. No trates un recibo offline como un e-CF final.

### Devoluciones y notas de crédito electrónicas

Cuando se devuelve desde POS Next una factura que ya tiene un e-CF 31, 32, 44 o 45, el retorno se emite como e-CF 34. POS Next identifica y valida el comprobante original de nuevo justo antes de contabilizar: exige que esté aceptado por DGII, que la devolución conserve la misma empresa y cliente, que el cliente tenga RNC/cédula válido y que haya una secuencia 34 disponible. Si falta el documento e-CF original o `dgii_encf` no está instalado/migrado, el retorno fiscal se detiene en vez de contabilizarse como una devolución normal. El XML referencia el documento e-CF, e-NCF, fecha y monto originales y usa el motivo ingresado en la devolución (o `Devolución de productos POS`). Una devolución total usa el código de modificación 1 (anulación total); una devolución parcial usa el código 3 (corrección de montos).

Para compañías con país `Dominican Republic`, POS Next permite incluir el ITBIS en la devolución hasta 30 días calendario desde la fecha de la factura. Después de ese plazo, la nota no rebaja el ITBIS: el reembolso se limita al precio pagado sin ese impuesto; si la factura no tenía ITBIS, no se descuenta nada. El backend elimina las filas de ITBIS y recalcula la devolución, además de mostrar el mismo importe en POS. Esta regla se basa en los artículos 8 y 28 del [Reglamento 293-11](https://dgii.gov.do/legislacion/reglamentos/Documents/2011/293-11.pdf) y en el [Informe Técnico e-CF de DGII](https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Informe%20T%C3%A9cnico%20e-CF%20v1.0.pdf), que establece el indicador 0 hasta 30 días y 1 cuando se supera ese plazo.

La nota e-CF 34 se muestra en **Invoice Management → e-CF Credit Notes**, donde se pueden buscar e-NCF, factura o cliente y revisar el estado DGII, Track ID, monto, factura modificada y e-NCF modificado. Desde esa lista se puede abrir la devolución o imprimirla; los formatos de servidor y local incluyen **Factura modificada** y **Comprobante fiscal modificado**. Si está activada la autoimpresión de POS o la impresión silenciosa, la devolución fiscal se imprime al crearse; también se puede imprimir manualmente desde la lista. El QR solo se imprime cuando el e-CF esté firmado/aceptado de acuerdo con las reglas existentes.

POS Next genera el registro y XML sin firma de forma automática desde el hook de contabilización; no realiza una segunda generación redundante desde el endpoint de pago, ni firma o transmite la nota a DGII. Para que tenga validez fiscal, completa la firma y el envío desde el flujo de `dgii_encf`; la lista refleja el estado que ese flujo registre. No se emite una nota electrónica para una devolución cuya factura original no tenga e-CF asociado. Ejecuta la migración y el build indicados a continuación para desplegar estos cambios.

Después de desplegar los cambios, ejecuta desde Bench:

```bash
bench --site <sitio> migrate
bench build --app pos_next
```

La cobertura del parser y las traducciones se puede ejecutar desde la raíz del repositorio:

```bash
python3 -m unittest pos_next.test_dgii_registry pos_next.test_dgii_registry_sync pos_next.test_dgii_ecf pos_next.test_es_translations pos_next.test_ar_translations
```

### Requisito de `dgii_encf` y activación desde POS Settings

La emisión electrónica de POS Next requiere que `dgii_encf` esté instalada y migrada en el mismo sitio ERPNext. En **POS Settings**, pulsa **Verify dgii_encf**: el servidor comprueba tanto la instalación como el estado global de facturación electrónica en `ECF Settings` para la empresa del perfil. Solo si ambos requisitos están activos se permite habilitar **Enable Electronic Invoicing (DGII)**; la comprobación también se ejecuta al abrir los ajustes. Si `ECF Settings` está pausado o no existe para esa empresa, la pantalla muestra el motivo y el backend rechaza una activación nueva, incluso por API o desde el formulario de Desk.

La metadata por perfil de POS Next también conserva los campos `invoice_type` y `post_change_gl_entries` del esquema nativo de ERPNext (con tipo, opciones y valor predeterminado correspondientes). Se mantienen ocultos en el formulario de perfil: ERPNext los consulta como ajustes globales en `tabSingles`, no como opciones por perfil. El hook de migración vuelve a sincronizar la metadata sin eliminar la tabla de configuraciones POS Next.

Durante `after_install`, `after_sync` y `after_migrate`, POS Next revisa la dependencia. Si `dgii_encf` no está instalada, desactiva únicamente `enable_electronic_invoicing` en los registros de `POS Settings` existentes; los registros nuevos tienen el ajuste apagado por defecto. Una instalación posterior de `dgii_encf` no activa e-CF automáticamente: verifica de nuevo desde POS Settings y habilítalo explícitamente. Si la app está instalada pero aún no migrada, ejecuta `bench --site <sitio> migrate` antes de activar o emitir.

La emisión requiere ambos controles: **Enable Electronic Invoicing (DGII)** en `POS Settings` del perfil y el control global habilitado en `ECF Settings` para la empresa del perfil. POS Next consulta el estado global por empresa; una empresa habilitada no habilita otra que esté pausada. Si `dgii_encf` está ausente o cualquiera de los controles está apagado, POS Next oculta los tipos e-CF, evita la consulta del padrón y permite guardar/enviar nuevas facturas y devoluciones por el flujo estándar de ERPNext, sin generar e-CF 31/32/44/45 o nota 34 ni consultar/reservar secuencias.

La pausa solo afecta emisiones futuras: no borra, cancela, edita ni renumera facturas contabilizadas, documentos `ECF Document` o secuencias ya usadas. Si un borrador ya tiene un documento e-CF asociado, no se limpian sus campos y la operación se bloquea para preservar el historial. Los valores antiguos `NULL` o ausentes del ajuste local se tratan como desactivados de forma segura; una activación local nueva solo se acepta cuando el control global por empresa está activo. El estado global apagado hace que POS Next no emita aunque el ajuste local almacenado aún figure activado.

El hook de `Sales Invoice` importa `pos_next.api.credit_notes` también para facturas ordinarias. El helper del control POS se carga de forma diferida en ese módulo para que una discrepancia temporal entre procesos/versiones no impida guardar una factura estándar; para emitir notas e-CF se necesita desplegar la versión compatible de POS Next y reiniciar backend/workers.

Para desplegar el ajuste, ejecuta `bench --site <sitio> migrate`, `bench build --app pos_next` y recarga el navegador. Cobertura focalizada: `python -m unittest pos_next.test_pos_ecf_toggle pos_next.test_ecf_credit_notes pos_next.test_dgii_ecf`.

## Replicar la implementación en otro sitio

La guía [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) resume las implementaciones versionadas, los hooks de instalación/migración, el orden de despliegue, las verificaciones y los datos que deben configurarse por sitio. Incluye las reglas actuales de impresión: precio efectivo cuando no hay descuento, descuento total por cantidad, importes positivos en notas e-CF 34 y datos del comprador para e-CF 32 desde RD$250,000.

## Pagos a proveedores desde POS

POS Next puede registrar pagos parciales o totales de facturas de compra con un `Payment Entry` estándar de ERPNext durante un turno abierto. Ese pago liquida Cuentas por pagar y reduce el efectivo esperado en el cierre bajo el método de caja seleccionado; no se registra como gasto POS ni se modifica el total vendido. La función está desactivada por defecto y requiere una cuenta `Cash` en moneda de la empresa. Consulta [Pagos POS a proveedores](docs/POS_SUPPLIER_PAYMENTS.md) para configuración, permisos y despliegue.

## Tipos de gastos en efectivo POS

En el perfil `POS Profile`, la tabla **Cash Expense Types** permite definir el nombre que verá el cajero y enlazarlo con una cuenta del catálogo contable. Al registrar un gasto, POS Next conserva la categoría seleccionada y contabiliza el mismo `Journal Entry` estándar usando la cuenta enlazada; la cuenta queda visible como detalle para auditoría. Si la tabla está vacía, se mantiene el selector anterior de cuentas de gastos. La categoría se incluye en el historial del turno y en el reporte `POS Expense Report`.


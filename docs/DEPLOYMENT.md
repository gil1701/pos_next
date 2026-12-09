# Replicar la implementación de POS Next en otro sitio

Esta guía describe qué comportamiento se distribuye con el código de POS Next, qué preparan automáticamente sus hooks y qué debe configurarse de forma independiente en cada sitio. El objetivo es desplegar la misma versión de la aplicación que se validó en el sitio de pruebas; **no** copiar la base de datos, secretos ni documentos fiscales de ese sitio.

## Qué incluye el código de la aplicación

| Área | Comportamiento incluido |
| --- | --- |
| Instalación y permisos | DocTypes, roles POS Next y una sincronización aditiva que conserva la matriz estándar de permisos ERPNext y las personalizaciones del sitio. |
| POS y localización | Interfaz POS, idiomas permitidos, traducciones disponibles y formato regional dominicano `es-DO` (coma de miles y punto decimal). |
| Impresión | Formatos `POS Next Receipt` y `POS Next EOD Report`; recibo local/offline y por QZ Tray; impuestos desglosados, código y precio del artículo, descuentos totales, datos de e-CF, vencimiento de secuencia y QR cuando el estado fiscal lo permite. |
| e-CF dominicano | Integración opcional con `dgii_encf`, tipos 31/32/44/45, consulta del padrón DGII importado localmente, creación/reutilización de clientes identificados y pausa coordinada por perfil y empresa. |
| Devoluciones | Devoluciones fiscales e-CF 34 enlazadas al comprobante original, consulta/listado e impresión de notas de crédito; importes fiscales de la nota se presentan positivos sin cambiar los valores contables internos. |
| Turnos | Apertura/cierre POS, conciliación de pagos y formato EOD. La impresión por navegador está disponible como alternativa a QZ Tray. |
| Asistente IA | Integración opcional con Frappe Flow para consultar artículos, descripciones, precios de lista y existencias desde el POS. El agente es de solo lectura y no agrega artículos al carrito. |

En los recibos, si no hay descuento se imprime el precio efectivo de la línea (`rate`); si existe descuento, se muestra el precio de referencia (`price_list_rate`) y el descuento por unidad multiplicado por la cantidad. Las notas e-CF 34 muestran importes positivos. Para e-CF 32 se imprimen los datos del comprador cuando el total es de RD$250,000 o más. El QR fiscal se incluye solamente cuando el comprobante cumple las condiciones de firma/estado que valida la integración; no se genera un QR de e-CF pendiente.

## Qué automatizan los hooks

- `after_install` prepara campos DGII opcionales de `Customer`, valores iniciales del padrón, formatos de impresión, formato predeterminado para perfiles que todavía no tienen uno y caché. Si la actualización automática del padrón está habilitada, encola su primera descarga.
- `required_apps` instala ERPNext antes que POS Next. `after_sync` sincroniza los permisos después de importar los fixtures de roles y aplica la protección de dependencia de `dgii_encf`. Esto evita que una fila `Custom DocPerm` de POS Next sustituya en la metadata del navegador los roles estándar de ERPNext y mantiene e-CF pausado si falta la app requerida.
- `after_migrate` repite las sincronizaciones necesarias: permisos, compatibilidad del interruptor e-CF, campos DGII, estado inicial del padrón, formatos de impresión y formato predeterminado. También resuelve la colisión del DocType `POS Settings` con el DocType Single de ERPNext.
- `bench build --app pos_next` compila el frontend; no se ejecuta dentro de los hooks de instalación porque requiere el runtime de Node/Yarn del entorno de despliegue.

La sincronización de `POS Next Receipt` parte del JSON versionado y añade los fragmentos de e-CF, QR, RNC emisor, desglose de impuestos y código de artículo. Además aplica las reglas de presentación de precios y descuentos. La sincronización reemplaza el HTML de esos formatos con la versión de la aplicación; no mantengas cambios manuales directamente en esos dos formatos si deben sobrevivir a una migración.

### Atención al migrar `POS Settings` legado

POS Next y ERPNext definen un DocType llamado `POS Settings` con estructuras distintas. `reclaim_pos_settings_doctype()` elimina la tabla y los metadatos/valores Single legados de ERPNext antes de cargar el DocType de POS Next; **no migra automáticamente esos valores a otro lugar**. Antes de migrar un sitio que ya use el `POS Settings` de ERPNext, genera un respaldo y exporta/revisa cualquier configuración que necesites conservar. La limpieza de ese DocType no debe confundirse con los registros por perfil de POS Next.

## Despliegue en un sitio nuevo

Ejecuta los comandos desde el directorio de Bench y usa una copia de pruebas antes de producción. La aplicación `dgii_encf` es opcional para usar POS Next, pero es requisito para emitir e-CF desde POS Next:

```bash
# Solo si el sitio utilizará facturación electrónica dominicana:
bench --site <sitio> install-app dgii_encf

bench --site <sitio> install-app pos_next
bench --site <sitio> migrate
bench build --app pos_next
bench restart
```

En despliegues con Docker, reinicia los servicios web y workers mediante el procedimiento propio del Compose/infraestructura después de migrar y construir. Verifica que backend, frontend y workers ejecuten el mismo checkout/versión. Luego haz una recarga completa del navegador.

Para actualizar un sitio donde ambas apps ya están instaladas, actualiza el checkout a la versión que se va a desplegar y ejecuta:

```bash
bench --site <sitio> backup --with-files
bench --site <sitio> migrate
bench build --app pos_next
bench restart
```

## Configuración que no se copia automáticamente

Los hooks instalan esquema y comportamientos, pero no replican los datos de negocio del sitio de prueba. Configura en el sitio destino:

1. Empresas, perfiles POS y sus usuarios; asigna cada usuario al perfil en su tabla **Users**. Las opciones de caja son deliberadas por perfil: por ejemplo, **Allow POS Expenses** permanece desactivada hasta que un administrador la habilite y configure el límite/cuentas correspondientes.
2. Cuentas, almacenes, listas de precios, plantillas de impuestos, grupos/territorios y demás datos base de ERPNext.
3. Si se usará e-CF: instala y migra `dgii_encf`; habilita la facturación global en `ECF Settings` para cada empresa; configura secuencias autorizadas, ambiente, certificados y demás credenciales en `dgii_encf`; verifica/importa el padrón DGII; luego pulsa **Verify dgii_encf** y activa el ajuste local en `POS Settings`.
4. Configura QZ Tray y su certificado en cada estación que necesite impresión silenciosa. La impresión por diálogo del navegador no requiere QZ Tray.
5. Revisa los roles/usuarios y permisos propios del negocio. POS Next instala definiciones de roles, pero no asigna automáticamente `POSNext Cashier` ni `Nexus POS Manager` a `Administrator` u otros usuarios.
6. Si se usará el asistente IA, usa una versión de Frappe que incluya Flow (v16.60 o posterior), configura un proveedor y un modelo habilitado en Flow, y asigna el rol `Flow User` a los usuarios del POS. Deja los roles del modelo vacíos o incluye los roles de los cajeros. Después de configurar el modelo, ejecuta `bench --site <sitio> migrate` para registrar el agente `pos_next/POS Product Assistant`; compila POS Next para publicar el botón. Al abrir el panel, selecciona `pos_next/POS Product Assistant` si Flow no lo tiene ya seleccionado. El panel requiere conexión a internet y consulta los datos con el usuario autenticado. El proveedor/modelo de Flow puede recibir la información de productos que se envía en cada consulta; elige una configuración que cumpla las políticas de privacidad del negocio. |

No copies entre sitios claves privadas, certificados, configuración de empresa, secuencias e-CF, clientes, facturas, documentos `ECF Document` ni sesiones de usuario. La pausa de emisión solo controla nuevas emisiones originadas en POS Next y conserva el historial y las secuencias existentes; no elimina ni modifica comprobantes ya emitidos.

## Verificación posterior

Desde Bench, confirma apps y salud:

```bash
bench version
bench --site <sitio> list-apps
bench --site <sitio> execute frappe.ping
```

Comprueba también en ERPNext que `POS Next Receipt` y `POS Next EOD Report` existan, que el primero esté asignado donde corresponda, que la metadata de `Journal Entry` mantenga los permisos estándar y que el padrón/estado de e-CF coincidan con la configuración del sitio.

En un checkout con las dependencias de Frappe disponibles, las regresiones más relacionadas con la instalación e impresión se ejecutan así:

```bash
python -m unittest pos_next.test_permission_sync pos_next.test_receipt_ecf pos_next.test_es_translations pos_next.test_ar_translations
```

La cobertura de integración e-CF y de notas de crédito está en `pos_next.test_pos_ecf_toggle`, `pos_next.test_dgii_ecf`, `pos_next.test_ecf_credit_notes` y las pruebas del padrón. Usa secuencias de prueba; las pruebas unitarias no sustituyen una validación de impresión en el dispositivo y sitio destino.
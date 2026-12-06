# Clasificación DGII de pagos POS

## Flujos contables en POS Next

POS Next conserva los cobros iniciales en las filas `Sales Invoice.payments`. Esas filas se envían con la factura y ERPNext contabiliza el movimiento al ejecutar `Sales Invoice.submit()`. **No se debe crear un `Payment Entry` adicional para esos mismos cobros**: hacerlo duplicaría los movimientos contables.

POS Next añade en `Mode of Payment` el campo configurable `DGII Payment Method`. Para cada forma de pago se selecciona explícitamente una categoría DGII: Efectivo, Cheque, Transferencia, Depósito, Tarjeta de débito, Tarjeta de crédito, Bono o certificado de regalo, Permuta, Notas de crédito u Otra forma. Al guardar y antes de contabilizar la factura, el backend copia la categoría configurada a `Sales Invoice Payment.dgii_payment_method`, por cada fila y sin modificar sus importes. No deduce la categoría del nombre de la cuenta, el modo, el estado `Paid` ni del saldo.

Una factura parcialmente pagada conserva únicamente los importes efectivamente recibidos en sus filas de pago; `outstanding_amount` permanece como crédito/saldo pendiente. Una venta a crédito total sin filas de pago no recibe una categoría inventada. El uso de crédito de cliente que POS Next trata por separado no se convierte en forma de pago bancaria o efectivo.

Los cobros posteriores a la contabilización siguen el flujo existente `add_payment_to_partial_invoice()`: POS Next crea un `Payment Entry` real por cada cobro, conserva las referencias y montos asignados por ERPNext, y establece `Payment Entry.dgii_payment_method` antes de insertar/contabilizar el asiento. Cada pago requiere una forma de pago explícita; no se aplica un valor predeterminado de efectivo.

Para facturas con tipo e-CF o B02, el backend rechaza el envío/cobro fiscal si falta la clasificación configurada o si no está disponible el campo fiscal requerido. Cuando `dgii_encf` no está instalado, se mantiene la compatibilidad: POS Next no importa su código ni bloquea el flujo contable normal. La clasificación no emite e-CF, reserva secuencias ni cambia la pausa global; los documentos fiscales ya emitidos tampoco se modifican.

## Cambio coordinado necesario en `dgii_encf`

El lector actual indicado por el contrato, `dgii_fiscal_reports.payment_entries.get_invoice_payment_entries()`, toma `Payment Entry` contabilizados y sus `Payment Entry Reference`. Eso recoge los cobros posteriores, pero **no ve los cobros iniciales de facturas POS**, porque esos se contabilizan directamente en `Sales Invoice.payments` y POS Next no crea un Payment Entry duplicado.

Para que el reporte 607 incluya ambos flujos, `dgii_encf` debe extender el lector para sumar, como fuente separada, las filas `Sales Invoice Payment` de facturas contabilizadas aplicables al 607 (POS, con `Sales Invoice Payment.dgii_payment_method` configurado), usando el monto real de cada fila, la categoría guardada y la factura padre como vínculo. Debe mantener los `Payment Entry` para cobros posteriores, excluir facturas canceladas y no sumar dos veces un mismo importe. Para pagos sin clasificación fiscal debe conservar el rechazo/señalización actual, no inferirla.

La suma del reporte debe conciliar los cobros efectivos: filas de pago inicial en la factura más Payment Entries posteriores asociados a ella; el saldo pendiente continúa como crédito. Esta modificación del lector es necesaria en `dgii_encf`; POS Next no altera esa aplicación ni crea asientos artificiales. El reporte 606 de compras no se alimenta de cobros de ventas POS y permanece fuera de este cambio.

## Despliegue y configuración

`bench migrate` crea los campos de configuración y persistencia de POS Next. Después, configura cada `Mode of Payment` que pueda usarse en ventas o cobros posteriores; no se proporciona un default porque la categoría depende del medio de pago real. No se requiere build de frontend para este cambio backend. Para que el reporte 607 quede completo, despliega también el lector coordinado de `dgii_encf` antes de usarlo con pagos iniciales POS.
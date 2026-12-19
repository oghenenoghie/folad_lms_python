"use client";

import { QRCodeSVG } from "qrcode.react";
import { Printer } from "lucide-react";
import { Button } from "@/components/ui/button";

/** QR code that opens the public verification page for this invoice. The
 * token is signed by the server; the QR carries nothing else. */
export function InvoiceQr({ url, invoiceNumber }: { url: string; invoiceNumber: string }) {
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border p-4">
      <div className="rounded bg-white p-2">
        <QRCodeSVG value={url} size={112} level="M" role="img" aria-label={`QR code to verify invoice ${invoiceNumber}`} />
      </div>
      <div className="max-w-sm space-y-2 text-sm">
        <p className="font-medium">Verify this invoice</p>
        <p className="text-muted-foreground">
          Scan to confirm this invoice is genuine and unchanged. If the amount or number is altered after issue, verification fails.
        </p>
        <Button type="button" variant="outline" size="sm" className="print:hidden" onClick={() => window.print()}>
          <Printer className="h-4 w-4" /> Print invoice
        </Button>
      </div>
    </div>
  );
}

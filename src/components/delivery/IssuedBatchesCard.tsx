import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export interface IssuedBatch {
  item_id: number;
  product_id: number;
  product_name?: string | null;
  batch_number: string;
  expiry_date?: string | null;
  quantity: number | string;
}

/** Batches that left the depot when the document was approved (earliest expiry first). */
export function IssuedBatchesCard({ allocations }: { allocations?: IssuedBatch[] }) {
  if (!allocations || allocations.length === 0) return null;
  return (
    <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
      <CardHeader>
        <CardTitle className="text-[#0C4CA1]">Issued Batches</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Product</TableHead>
              <TableHead>Batch</TableHead>
              <TableHead>Expiry</TableHead>
              <TableHead className="text-right">Quantity</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {allocations.map((row, index) => (
              <TableRow key={`${row.item_id}-${row.batch_number}`} className={index % 2 === 0 ? "bg-white" : "bg-gray-50"}>
                <TableCell className="font-medium">{row.product_name || `Product ${row.product_id}`}</TableCell>
                <TableCell className="font-mono text-xs">{row.batch_number}</TableCell>
                <TableCell>{row.expiry_date ? new Date(row.expiry_date).toLocaleDateString() : "—"}</TableCell>
                <TableCell className="text-right">{Number(row.quantity).toLocaleString()}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

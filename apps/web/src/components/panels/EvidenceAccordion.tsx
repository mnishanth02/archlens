import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { ConfidenceBadge } from "@/components/common/ConfidenceBadge";
import type { EvidenceItem } from "@/types";

const kindLabels: Record<EvidenceItem["kind"], string> = {
  code: "Code",
  config: "Config",
  filename: "Filename",
  manual: "Manual",
};

interface EvidenceAccordionProps {
  evidence: EvidenceItem[];
}

export function EvidenceAccordion({ evidence }: EvidenceAccordionProps) {
  if (evidence.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">No evidence available</p>
    );
  }

  return (
    <Accordion type="multiple" className="w-full">
      {evidence.map((item, index) => (
        <AccordionItem key={index} value={`evidence-${index}`}>
          <AccordionTrigger className="hover:no-underline">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <Badge variant="outline" className="font-mono text-xs">
                {kindLabels[item.kind] ?? item.kind}
              </Badge>
              <ConfidenceBadge confidence={item.confidence} />
              {item.file && (
                <span
                  className="max-w-[200px] truncate font-mono text-xs text-muted-foreground"
                  title={item.file}
                >
                  {item.file}
                </span>
              )}
            </div>
          </AccordionTrigger>
          <AccordionContent>
            <div className="space-y-2 px-1 pb-2 pt-1">
              <p className="text-sm">{item.detail}</p>
              {item.locator && (
                <pre className="overflow-x-auto rounded bg-muted px-3 py-2 text-xs">
                  <code>{item.locator}</code>
                </pre>
              )}
              {item.source_scan_id && (
                <p className="text-xs text-muted-foreground">
                  Scan:{" "}
                  <span className="font-mono">{item.source_scan_id}</span>
                </p>
              )}
            </div>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}

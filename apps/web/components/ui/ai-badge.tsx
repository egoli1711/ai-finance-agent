import { AlertTriangle, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { AI_DISCLAIMER_TR } from "@/lib/finance/format";
import { cn } from "@/lib/utils";

export function AiGeneratedBadge({ className }: { className?: string }) {
  return (
    <Badge variant="ai" className={cn("font-semibold", className)}>
      <Sparkles className="h-3 w-3" aria-hidden="true" />
      AI tarafından oluşturuldu
    </Badge>
  );
}

export function DisclaimerBanner({
  message = AI_DISCLAIMER_TR,
  className,
}: {
  message?: string;
  className?: string;
}) {
  return (
    <div
      role="note"
      aria-label="Finansal tavsiye feragatnamesi"
      className={cn(
        "rounded-xl border border-warning-border bg-warning-surface p-4 text-sm text-warning",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <p className="leading-relaxed">
          <strong>Finansal tavsiye değildir:</strong> {message}
        </p>
      </div>
    </div>
  );
}

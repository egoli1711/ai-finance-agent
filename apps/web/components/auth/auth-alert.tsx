import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils";

export interface AuthAlertProps {
  variant: "error" | "success" | "info";
  message: string;
  className?: string;
}

export function AuthAlert({ variant, message, className }: AuthAlertProps) {
  const isError = variant === "error";
  const isSuccess = variant === "success";
  const Icon = isError ? AlertCircle : isSuccess ? CheckCircle2 : Info;

  return (
    <div
      role={isError ? "alert" : "status"}
      aria-live={isError ? "assertive" : "polite"}
      className={cn(
        "flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-sm leading-relaxed",
        isError && "border-destructive/30 bg-red-50 text-destructive",
        isSuccess && "border-success/25 bg-success-surface text-success",
        variant === "info" && "border-accent/25 bg-blue-50 text-blue-900",
        className,
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p>{message}</p>
    </div>
  );
}

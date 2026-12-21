import { Link } from "@tanstack/react-router"
import { BookOpenCheck } from "lucide-react"

import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({ variant = "full", className, asLink = true }: LogoProps) {
  const text = (
    <span className={cn("leading-tight", variant === "responsive" && "group-data-[collapsible=icon]:hidden")}>
      <b className="block">TOEIC Reading</b>
      <span className="text-xs text-muted-foreground">Website giảng viên</span>
    </span>
  )
  const content = (
    <span className={cn("flex items-center gap-2", className)}>
      <BookOpenCheck className="size-6 text-primary shrink-0" aria-hidden />
      {variant !== "icon" && text}
    </span>
  )
  if (!asLink) return content
  return <Link to="/" aria-label="TOEIC Reading - Tổng quan">{content}</Link>
}

import {
  Briefcase,
  Car,
  Coins,
  CreditCard,
  HeartPulse,
  Home,
  Landmark,
  PiggyBank,
  PlusCircle,
  Shield,
  ShoppingBag,
  ShoppingCart,
  Tag,
  Tv,
  Utensils,
  Wallet,
  Zap,
} from "lucide-react";

const ICON_MAP = {
  home: Home,
  zap: Zap,
  "shopping-cart": ShoppingCart,
  shield: Shield,
  tv: Tv,
  car: Car,
  "heart-pulse": HeartPulse,
  utensils: Utensils,
  "shopping-bag": ShoppingBag,
  "piggy-bank": PiggyBank,
  tag: Tag,
  briefcase: Briefcase,
  landmark: Landmark,
  coins: Coins,
  "plus-circle": PlusCircle,
  wallet: Wallet,
  "credit-card": CreditCard,
} as const;

export const AVAILABLE_ICONS = Object.keys(ICON_MAP) as (keyof typeof ICON_MAP)[];

export function IconBadge({
  icon,
  color = "#64748b",
  size = "md",
}: {
  icon?: string | null;
  color?: string | null;
  size?: "sm" | "md" | "lg";
}) {
  const Icon = (icon && icon in ICON_MAP ? ICON_MAP[icon as keyof typeof ICON_MAP] : Tag) || Tag;
  const dims =
    size === "sm"
      ? "w-7 h-7 rounded-lg"
      : size === "lg"
        ? "w-11 h-11 rounded-xl"
        : "w-9 h-9 rounded-xl";
  const iconSize = size === "sm" ? 14 : size === "lg" ? 20 : 17;
  const c = color || "#64748b";

  return (
    <span
      className={`inline-flex items-center justify-center shrink-0 ${dims}`}
      style={{ backgroundColor: `${c}20`, color: c }}
    >
      <Icon size={iconSize} />
    </span>
  );
}

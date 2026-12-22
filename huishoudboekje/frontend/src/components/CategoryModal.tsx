import { useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";
import type { Category, CategoryKind } from "../types";
import { AVAILABLE_ICONS, IconBadge } from "./IconBadge";

const COLORS = [
  "#3b82f6",
  "#f59e0b",
  "#10b981",
  "#6366f1",
  "#8b5cf6",
  "#06b6d4",
  "#ef4444",
  "#ec4899",
  "#f97316",
  "#14b8a6",
  "#64748b",
];

export function CategoryModal({
  category,
  onClose,
  onSaved,
}: {
  category: Category | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(category?.name ?? "");
  const [kind, setKind] = useState<CategoryKind>(category?.kind ?? "expense");
  const [icon, setIcon] = useState(category?.icon ?? "tag");
  const [color, setColor] = useState(category?.color ?? "#3b82f6");
  const [monthlyBudget, setMonthlyBudget] = useState(
    category?.monthly_budget !== null && category?.monthly_budget !== undefined ? String(category.monthly_budget) : ""
  );
  const [isFixedDefault, setIsFixedDefault] = useState(category?.is_fixed_default ?? false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const hasBudget = monthlyBudget.trim() !== "";
      const payload = {
        name: name.trim(),
        kind,
        icon,
        color,
        monthly_budget: hasBudget ? Number(monthlyBudget) : null,
        clear_budget: !hasBudget,
        is_fixed_default: isFixedDefault,
      };
      if (category) {
        await api.updateCategory(category.id, payload);
      } else {
        await api.createCategory(payload);
      }
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{category ? "Categorie bewerken" : "Nieuwe categorie"}</h3>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {error && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">{error}</div>}

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Naam</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="bijv. Boodschappen"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Type</label>
              <select
                value={kind}
                onChange={(e) => setKind(e.target.value as CategoryKind)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="expense">Uitgaven</option>
                <option value="income">Inkomsten</option>
                <option value="both">Beide</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Maandbudget (€, optioneel)</label>
              <input
                type="number"
                min={0}
                step="0.01"
                value={monthlyBudget}
                onChange={(e) => setMonthlyBudget(e.target.value)}
                placeholder="Geen limiet"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={isFixedDefault}
              onChange={(e) => setIsFixedDefault(e.target.checked)}
              className="rounded border-slate-300"
            />
            Meestal een vaste last / terugkerende post
          </label>

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Kleur</label>
            <div className="flex flex-wrap gap-1.5">
              {COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setColor(c)}
                  className={`w-6 h-6 rounded-full border-2 ${color === c ? "border-slate-900 dark:border-white scale-110" : "border-transparent"}`}
                  style={{ backgroundColor: c }}
                />
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Icoon</label>
            <div className="flex flex-wrap gap-1.5">
              {AVAILABLE_ICONS.map((ic) => (
                <button
                  key={ic}
                  type="button"
                  onClick={() => setIcon(ic)}
                  className={`p-1 rounded-xl border ${icon === ic ? "border-sky-500 bg-sky-50 dark:bg-sky-950/40" : "border-transparent hover:bg-slate-100 dark:hover:bg-slate-800"}`}
                >
                  <IconBadge icon={ic} color={color} size="sm" />
                </button>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              Annuleren
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-sky-500 hover:bg-sky-600 text-white disabled:opacity-50"
            >
              {saving ? "Opslaan..." : "Opslaan"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

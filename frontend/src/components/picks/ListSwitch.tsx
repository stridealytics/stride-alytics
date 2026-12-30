import type { PickList } from "../../types";
import { Button } from "../ui";

const LISTS: { value: PickList; label: string }[] = [
  { value: "weekly", label: "Weekly" },
  { value: "daily", label: "Daily" },
];

/** Chooses which pick list a results page shows. */
export function ListSwitch({ value, onChange }: { value: PickList; onChange: (list: PickList) => void }) {
  return (
    <div role="group" aria-label="Pick List" className="flex gap-2">
      {LISTS.map((list) => (
        <Button
          key={list.value}
          size="sm"
          variant={value === list.value ? "primary" : "secondary"}
          aria-pressed={value === list.value}
          onClick={() => onChange(list.value)}
        >
          {list.label}
        </Button>
      ))}
    </div>
  );
}

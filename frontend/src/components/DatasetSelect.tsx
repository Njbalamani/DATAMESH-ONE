import { useApi } from "../hooks/useApi";
import type { Dataset, Paged } from "../api/types";

export function DatasetSelect({
  value,
  onChange,
  className = "input",
  placeholder = "Select a dataset",
}: {
  value: string | number;
  onChange: (value: string) => void;
  className?: string;
  placeholder?: string;
}) {
  const { data, loading } = useApi<Paged<Dataset>>("/catalog/datasets/?page_size=200&ordering=name&is_active=true");
  return (
    <select className={className} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{loading ? "Loading datasets…" : placeholder}</option>
      {data?.results.map((dataset) => (
        <option key={dataset.id} value={dataset.id}>
          {dataset.name}
        </option>
      ))}
    </select>
  );
}

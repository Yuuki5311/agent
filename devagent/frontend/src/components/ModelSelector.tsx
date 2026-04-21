type Model = "auto" | "ollama" | "gemini";

interface Props {
  value: Model;
  onChange: (m: Model) => void;
}

export function ModelSelector({ value, onChange }: Props) {
  const options: { label: string; value: Model }[] = [
    { label: "自动", value: "auto" },
    { label: "Ollama", value: "ollama" },
    { label: "Gemini", value: "gemini" },
  ];

  return (
    <div className="flex gap-1">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
            value === o.value
              ? "bg-blue-600 text-white"
              : "bg-gray-700 text-gray-300 hover:bg-gray-600"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}


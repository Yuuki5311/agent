export interface Task {
  id: string;
  title: string;
  status: "pending" | "running" | "done" | "failed";
}

interface Props {
  tasks: Task[];
  onUpdateStatus?: (index: number, status: Task["status"]) => void;
}

const STATUS_ICON: Record<Task["status"], string> = {
  pending: "⏳",
  running: "🔄",
  done: "✅",
  failed: "❌",
};

export function TaskBoard({ tasks, onUpdateStatus }: Props) {
  if (tasks.length === 0) {
    return (
      <div className="p-4 text-gray-500 text-sm">
        暂无任务。输入一个目标，agent 会自动拆解。
      </div>
    );
  }

  return (
    <div className="p-4 space-y-2">
      {tasks.map((task, i) => (
        <div key={task.id} className="flex items-start gap-2 text-sm group">
          <span className="mt-0.5">{STATUS_ICON[task.status]}</span>
          <span className={`flex-1 ${task.status === "done" ? "text-gray-500 line-through" : "text-gray-100"}`}>
            {task.title}
          </span>
          {onUpdateStatus && task.status !== "done" && (
            <button
              onClick={() => onUpdateStatus(i, "done")}
              className="opacity-0 group-hover:opacity-100 text-xs text-gray-500 hover:text-green-400 transition-opacity"
              title="标记完成"
            >
              ✓
            </button>
          )}
        </div>
      ))}
    </div>
  );
}


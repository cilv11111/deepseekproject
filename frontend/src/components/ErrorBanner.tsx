interface ErrorBannerProps {
  message: string | null;
  onClose: () => void;
}

export default function ErrorBanner({ message, onClose }: ErrorBannerProps) {
  if (!message) return null;

  return (
    <div
      role="alert"
      className="flex items-center justify-between border-b border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700"
    >
      <span>{message}</span>
      <button type="button" onClick={onClose} className="ml-3 text-xs underline">
        关闭
      </button>
    </div>
  );
}

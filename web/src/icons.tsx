const PATHS = {
  today: "M4 11.5 12 5l8 6.5V20H4zM9.5 20v-5h5v5",
  khata: "M6 4h11a2 2 0 0 1 2 2v14H8a2 2 0 0 1-2-2zM6 17.5h13M9.5 8.5h6M9.5 12h6",
  stock: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8",
  settings: "M4 7h9M17 7h3M4 12h3M11 12h9M4 17h7M15 17h5M15 5v4M9 10v4M13 15v4",
  mic: "M12 4a3 3 0 0 0-3 3v4a3 3 0 0 0 6 0V7a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v3.5",
  stop: "M7 7h10v10H7z",
  sound: "M4 10v4h3l4 4V6l-4 4zM15 9.5a4 4 0 0 1 0 5M17.5 7a7.5 7.5 0 0 1 0 10",
  eye: "M3 12s3.5-6 9-6 9 6 9 6-3.5 6-9 6-9-6-9-6zM12 9.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z",
  eye_off: "M4 4l16 16M9.5 6.4A9 9 0 0 1 12 6c5.500 0 9 6 9 6a15 15 0 0 1-2.700 3.300M6 8.200A15 15 0 0 0 3 12s3.500 6 9 6a9 9 0 0 0 3.500-.7",
  back: "M14.500 5.500 8 12l6.500 6.500",
} as const;

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>;
}

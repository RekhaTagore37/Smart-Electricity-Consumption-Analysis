// Typical ratings and usage for common Indian household appliances. These are starting
// points only — users should edit watts/hours to match their appliance label and habits.
// For cycling appliances (refrigerator) `watts` is the average draw, not the compressor peak.
export const APPLIANCE_PRESETS = [
  { name: "Ceiling fan", category: "fan", watts: 75, quantity: 3, hours_per_day: 10, days_per_month: 30 },
  { name: "BLDC ceiling fan", category: "fan", watts: 30, quantity: 1, hours_per_day: 10, days_per_month: 30 },
  { name: "LED bulb", category: "lighting", watts: 9, quantity: 6, hours_per_day: 6, days_per_month: 30 },
  { name: "LED tube light", category: "lighting", watts: 20, quantity: 3, hours_per_day: 6, days_per_month: 30 },
  { name: "Refrigerator", category: "refrigeration", watts: 60, quantity: 1, hours_per_day: 24, days_per_month: 30 },
  { name: "Air conditioner (1.5 ton)", category: "cooling", watts: 1500, quantity: 1, hours_per_day: 6, days_per_month: 30 },
  { name: "Air cooler", category: "cooling", watts: 200, quantity: 1, hours_per_day: 8, days_per_month: 30 },
  { name: "LED TV", category: "entertainment", watts: 80, quantity: 1, hours_per_day: 5, days_per_month: 30 },
  { name: "Washing machine", category: "laundry", watts: 500, quantity: 1, hours_per_day: 1, days_per_month: 12 },
  { name: "Water heater (geyser)", category: "heating", watts: 2000, quantity: 1, hours_per_day: 1, days_per_month: 30 },
  { name: "Water pump (1 HP)", category: "pump", watts: 750, quantity: 1, hours_per_day: 1, days_per_month: 30 },
  { name: "Electric iron", category: "heating", watts: 1000, quantity: 1, hours_per_day: 0.5, days_per_month: 15 },
  { name: "Microwave oven", category: "kitchen", watts: 1200, quantity: 1, hours_per_day: 0.25, days_per_month: 30 },
  { name: "Mixer grinder", category: "kitchen", watts: 500, quantity: 1, hours_per_day: 0.25, days_per_month: 30 },
  { name: "Induction cooktop", category: "kitchen", watts: 1800, quantity: 1, hours_per_day: 1, days_per_month: 30 },
  { name: "Laptop", category: "computing", watts: 65, quantity: 1, hours_per_day: 6, days_per_month: 30 },
  { name: "Desktop computer", category: "computing", watts: 150, quantity: 1, hours_per_day: 4, days_per_month: 30 },
  { name: "Wi-Fi router", category: "computing", watts: 10, quantity: 1, hours_per_day: 24, days_per_month: 30 },
];

export const presetKwh = (p) => (p.watts * p.quantity * p.hours_per_day * p.days_per_month) / 1000;

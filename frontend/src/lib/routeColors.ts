// Identity colours for route A/B/C (the selected route is drawn in risk colours instead).
export const ROUTE_COLORS = ["#2563eb", "#0d9488", "#7c3aed", "#be185d"];
export const routeColor = (index: number) => ROUTE_COLORS[index % ROUTE_COLORS.length];

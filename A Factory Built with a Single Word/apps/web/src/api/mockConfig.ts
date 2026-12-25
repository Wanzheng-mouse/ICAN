// Mock configuration — controls whether API modules fall back to mock data.
// Reads VITE_USE_MOCK (global) and VITE_USE_SIMULATION_MOCK (simulation module)
// to decide data source per module. Mock -> real API switch is per-module,
// never a single global toggle.

export type MockModule = string;

const GLOBAL_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
const SIM_MOCK = import.meta.env.VITE_USE_SIMULATION_MOCK === 'true';

// Modules that use the simulation mock flag instead of the global flag.
const SIMULATION_MODULES: MockModule[] = [
  'simulation',
  'simulationStream',
  'evolution',
];

/**
 * Check whether a given API module should use mock data.
 * Simulation-related modules respect VITE_USE_SIMULATION_MOCK;
 * all other modules respect VITE_USE_MOCK.
 */
export function isMockEnabled(module: MockModule): boolean {
  if (SIMULATION_MODULES.includes(module)) {
    return SIM_MOCK;
  }
  return GLOBAL_MOCK;
}

/** Configuration record for debugging / inspection. */
export const MOCK_CONFIG: Record<string, boolean> = {
  global: GLOBAL_MOCK,
  simulation: SIM_MOCK,
};

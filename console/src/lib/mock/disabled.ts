// The build that dkoi serves at /ui swaps the demo module for this one, so no mock data ships in it.
function unavailable(): never {
	throw new Error('demo mode is not part of this build');
}

export const listDevices = unavailable;
export const getCapabilities = unavailable;
export const getDevice = unavailable;
export const getControls = unavailable;
export const getAsyncApi = unavailable;
export const getOpenApi = unavailable;
export const getProtocols = unavailable;
export const getScenarios = unavailable;
export const startScenario = unavailable;
export const resetScenario = unavailable;
export const sendControl = unavailable;
export const getScenarioStatus = unavailable;
export const getClock = unavailable;
export const advanceClock = unavailable;
export const pauseClock = unavailable;
export const resumeClock = unavailable;
export const startFault = unavailable;

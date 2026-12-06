export function clonePosSettings(settings) {
	return JSON.parse(JSON.stringify(settings || {}));
}

export function getChangedPosSettings(settings, originalSettings) {
	if (!originalSettings) {
		return { ...settings };
	}

	return Object.fromEntries(
		Object.entries(settings || {}).filter(
			([key, value]) => JSON.stringify(value) !== JSON.stringify(originalSettings[key]),
		),
	);
}
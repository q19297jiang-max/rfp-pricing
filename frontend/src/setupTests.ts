import '@testing-library/jest-dom';
import { afterAll, beforeAll, vi } from 'vitest';

const SUPPRESSED_WARNING_PATTERNS = [
	/React Router Future Flag Warning/i,
	/not wrapped in act/i,
];

const shouldSuppress = (value: unknown) => {
	const text = String(value ?? '');
	return SUPPRESSED_WARNING_PATTERNS.some((pattern) => pattern.test(text));
};

const originalConsoleError = console.error;
const originalConsoleWarn = console.warn;

beforeAll(() => {
	if (typeof window.HTMLElement !== 'undefined' && !window.HTMLElement.prototype.scrollIntoView) {
		Object.defineProperty(window.HTMLElement.prototype, 'scrollIntoView', {
			configurable: true,
			writable: true,
			value: vi.fn(),
		});
	}

	vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => {
		if (args.some(shouldSuppress)) return;
		originalConsoleError(...args);
	});

	vi.spyOn(console, 'warn').mockImplementation((...args: unknown[]) => {
		if (args.some(shouldSuppress)) return;
		originalConsoleWarn(...args);
	});
});

afterAll(() => {
	vi.restoreAllMocks();
});

// Design Tokens for GURIQ Frontend
// This file exports CSS custom properties as JavaScript constants for use in components

export const designTokens = {
  // Spacing
  space: {
    "0": '0px',
    "1": '4px',
    "2": '8px',
    "3": '12px',
    "4": '16px',
    "5": '20px',
    "6": '24px',
    "7": '28px',
    "8": '32px',
    "9": '36px',
    "10": '40px',
  } as const,

  // Border Radius
  radius: {
    none: '0px',
    sm: '4px',
    base: '6px',
    md: '8px',
    lg: '12px',
    xl: '16px',
    '2xl': '20px',
    full: '9999px',
  } as const,

  // Shadows
  shadow: {
    sm: '0 1px 2px 0 rgb(0 0 0 / 0.05)',
    base: '0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)',
    md: '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
    lg: '0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -2px rgb(0 0 0 / 0.1)',
    xl: '0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1)',
    '2xl': '0 25px 50px -12px rgb(0 0 0 / 0.25)',
    glass: '0 8px 30px rgb(0 0 0 / 0.04)',
  } as const,

  // Transitions
  duration: {
    75: '75ms',
    100: '100ms',
    150: '150ms',
    200: '200ms',
    300: '300ms',
    500: '500ms',
    700: '700ms',
    1000: '1000ms',
  } as const,

  // Easing
  ease: {
    'in-out': 'cubic-bezier(0.4, 0, 0.2, 1)',
    out: 'cubic-bezier(0, 0, 0.2, 1)',
    in: 'cubic-bezier(0.4, 0, 1, 1)',
  } as const,

  // Glassmorphism
  glass: {
    bg: 'rgba(255, 255, 255, 0.72)',
    blur: '14px',
    border: 'rgba(255, 255, 255, 0.65)',
  } as const,

  // Animation Presets (Spring-like configurations for Framer Motion)
  spring: {
    default: { damping: 20, stiffness: 170 },
    slow: { damping: 28, stiffness: 120 },
    fast: { damping: 12, stiffness: 250 },
  },
};

// Helper functions for generating CSS values
export const getSpacing = (value: number | string): string => {
  const key = typeof value === 'number' ? String(value) : value;
  return (designTokens.space as Record<string, string>)[key] ?? '0px';
};

export const getRadius = (value: string): string => {
  return (designTokens.radius as Record<string, string>)[value] ?? value;
};

export const getShadow = (value: string): string => {
  return (designTokens.shadow as Record<string, string>)[value] ?? value;
};

export const getDuration = (value: number | string): string => {
  const key = typeof value === 'number' ? String(value) : value;
  return (designTokens.duration as Record<string, string>)[key] ?? '200ms';
};

export const getEase = (value: string): string => {
  return (designTokens.ease as Record<string, string>)[value] ?? designTokens.ease['in-out'];
};

export const getSpring = (value: keyof typeof designTokens.spring) => {
  return designTokens.spring[value];
};
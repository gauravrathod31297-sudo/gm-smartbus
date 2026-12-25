/** The top of a chart axis: the next clean, even number, so the middle line is a whole number too. */
export function scaleTop(most: number) {
 if (most <= 2) return 2;
 const ten = 10 ** Math.floor(Math.log10(most));
 return [2, 4, 6, 8, 10, 20].map((n) => n * ten).find((n) => n >= most)!;
}

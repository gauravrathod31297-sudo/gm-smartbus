export const LOOK_KEY='gm-smartbus-look';
/** Runs in the page head, before anything is painted. It holds no data from outside. */
export const lookScript=`try{document.documentElement.dataset.look=localStorage.getItem('${LOOK_KEY}')==='light'?'light':'dark'}catch{}`;

/**
 * The Wrapped banner's hand of posters, kept alive (src/components/WrappedBanner.astro).
 *
 * Three posters are fanned in the cell and a fourth waits under it. Every few seconds the front
 * poster is flicked away, the other two move up a place, and the fourth is dealt in at the back,
 * from the whole deck, shuffled for this visit; a light crosses the new front print. While it
 * waits, each poster breathes on its own rhythm. Under a pointer the hand leans toward it, the
 * light on the prints follows it, the hand spreads, lifts and stops dealing until the pointer
 * leaves. Off screen nothing runs. Under reduced motion none of this starts: the hand holds still
 * as the CSS fans it.
 */
import gsap from 'gsap';

const EVERY = 3.4; // seconds between deals
const OUT = 'power2.in';
const SETTLE = 'expo.out';

// Where the three cards sit, back to front, as a share of a card's own size; s = 0 at rest, 1 spread.
function slot(i: number, s: number) {
  const d = i - 1; // -1 back left, 0 middle, 1 front right
  return {
    xPercent: -50 + d * (34 + 6 * s),
    yPercent: (d === 0 ? -1 - 5 * s : 3) + (s ? -2 : 0),
    rotation: d * (10 + 4 * s) - (d === 0 ? 1 - s : 0),
    z: i * 24 + s * 20,
    zIndex: i + 1,
  };
}

export function liven(banner: HTMLElement, deck: string[]) {
  const stage = banner.querySelector<HTMLElement>('.wb-stage');
  const all = [...banner.querySelectorAll<HTMLElement>('.wb-card')];
  if (!stage || all.length < 4) return;
  let next = all.length; // the deck was dealt in order into the four cards

  const mm = gsap.matchMedia();
  mm.add('(prefers-reduced-motion: no-preference)', () => {
    banner.dataset.live = '';
    let hand = all.slice(0, 3); // back to front
    let waiting = all[3];
    let spread = 0;
    let dealing: gsap.core.Timeline | null = null;
    const glint = (card: HTMLElement) => card.querySelector<HTMLElement>('.wb-glint');
    const img = (card: HTMLElement) => card.querySelector('img');

    gsap.set(all, { clearProps: 'transform', x: 0, y: 0 });
    hand.forEach((card, i) =>
      gsap.set(card, { ...slot(i, 0), yPercent: 120, rotation: (i - 1) * -18, autoAlpha: 1 }),
    );
    gsap.set(waiting, { ...slot(0, 0), yPercent: 120, rotation: -24, autoAlpha: 0 });

    // Each print breathes on its own rhythm, inside the card, so a deal never fights it.
    const breath = all.map((card, i) =>
      gsap.to(card.querySelector('.wb-float'), {
        yPercent: -1.6,
        rotation: i % 2 ? 0.9 : -0.9,
        duration: 2.2 + i * 0.37,
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
        paused: true,
      }),
    );

    // Lay the hand out where it belongs now (after a deal, or when the pointer comes or goes).
    const layout = (duration: number) =>
      hand.forEach((card, i) =>
        gsap.to(card, { ...slot(i, spread), '--raise': spread, duration, ease: SETTLE, overwrite: 'auto' }),
      );

    const sweep = (card: HTMLElement) =>
      gsap.fromTo(
        glint(card),
        { xPercent: -30, opacity: 0 },
        {
          xPercent: 30,
          opacity: 0.9,
          duration: 1.1,
          ease: 'power2.inOut',
          yoyo: true,
          repeat: 1,
          repeatDelay: -0.55,
        },
      );

    // Flick the front poster away, move the other two up, deal the waiting one in at the back.
    async function deal() {
      if (dealing || spread) return schedule();
      const incoming = waiting;
      await img(incoming)
        ?.decode()
        .catch(() => {});
      const [back, middle, front] = hand;
      gsap.set(front, { zIndex: 4 });
      gsap.set(incoming, {
        ...slot(0, 0),
        yPercent: 115,
        rotation: -26,
        zIndex: 0,
        autoAlpha: 1,
        '--raise': 0,
      });
      dealing = gsap
        .timeline({
          onComplete() {
            hand = [incoming, back, middle];
            waiting = front;
            gsap.set(waiting, { autoAlpha: 0, zIndex: 0 });
            const pic = img(waiting);
            if (pic && deck.length) pic.src = `/wrapped/${deck[next++ % deck.length]}.webp`;
            dealing = null;
            if (spread) layout(0.6);
            schedule();
          },
        })
        .to(front, {
          xPercent: '+=95',
          yPercent: -38,
          rotation: 34,
          z: 120,
          '--raise': 1,
          duration: 0.55,
          ease: OUT,
        })
        .to(front, { autoAlpha: 0, duration: 0.2, ease: 'none' }, '-=0.2')
        .to(middle, { ...slot(2, 0), duration: 0.9, ease: SETTLE }, 0.12)
        .to(back, { ...slot(1, 0), duration: 0.9, ease: SETTLE }, 0.18)
        .to(incoming, { ...slot(0, 0), duration: 1.05, ease: SETTLE }, 0.24)
        .add(() => void sweep(middle), 0.35);
    }

    const timer = gsap.delayedCall(EVERY, deal).pause();
    function schedule() {
      timer.restart(true);
      if (!seen) timer.pause();
    }

    // The first time the banner is seen, the hand is dealt in from under the cell.
    let seen = false;
    let entered = false;
    const watch = new IntersectionObserver(
      ([entry]) => {
        seen = entry.isIntersecting;
        breath.forEach((t) => (seen ? t.play() : t.pause()));
        if (!seen) return timer.pause();
        if (!entered) {
          entered = true;
          hand.forEach((card, i) =>
            gsap.to(card, { ...slot(i, 0), duration: 1.2, ease: SETTLE, delay: 0.15 + i * 0.13 }),
          );
          gsap.delayedCall(0.9, () => void sweep(hand[2]));
          return schedule();
        }
        if (!dealing) timer.resume();
      },
      { threshold: 0.3 },
    );
    watch.observe(banner);

    // The pointer: the hand leans toward it and spreads; the light on the prints follows it.
    const fine = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
    const leanY = gsap.quickTo(stage, 'rotationY', { duration: 0.6, ease: 'power3.out' });
    const leanX = gsap.quickTo(stage, 'rotationX', { duration: 0.6, ease: 'power3.out' });
    const deckCell = banner.querySelector<HTMLElement>('.wb-deck');
    const move = (e: PointerEvent) => {
      const r = (deckCell ?? banner).getBoundingClientRect();
      const px = gsap.utils.clamp(-1, 1, (e.clientX - (r.left + r.width / 2)) / r.width);
      const py = gsap.utils.clamp(-1, 1, (e.clientY - (r.top + r.height / 2)) / r.height);
      leanY(px * 14);
      leanX(-py * 9);
      hand.forEach((card, i) =>
        gsap.to(glint(card), {
          xPercent: px * 28 - (i - 1) * 6,
          opacity: 0.75,
          duration: 0.5,
          ease: 'power3.out',
          overwrite: 'auto',
        }),
      );
    };
    const enter = () => {
      spread = 1;
      timer.pause();
      if (!dealing) layout(0.6);
    };
    const leave = () => {
      spread = 0;
      leanY(0);
      leanX(0);
      gsap.to(all.map(glint), { opacity: 0, duration: 0.4, ease: 'power2.out', overwrite: 'auto' });
      if (!dealing) layout(0.7);
      schedule();
    };
    if (fine) {
      banner.addEventListener('pointerenter', enter);
      banner.addEventListener('pointermove', move);
      banner.addEventListener('pointerleave', leave);
    }
    banner.addEventListener('focusin', enter);
    banner.addEventListener('focusout', leave);

    return () => {
      watch.disconnect();
      banner.removeEventListener('pointerenter', enter);
      banner.removeEventListener('pointermove', move);
      banner.removeEventListener('pointerleave', leave);
      banner.removeEventListener('focusin', enter);
      banner.removeEventListener('focusout', leave);
      delete banner.dataset.live;
      gsap.set([...all, stage, ...all.map(glint)], { clearProps: 'all' });
    };
  });
}

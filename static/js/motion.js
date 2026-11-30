/* Decorative motion for the dark design. No data requests or form behaviour. */
(() => {
  'use strict';

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)');
  const frameInterval = 1000 / 30;
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

  function initialise() {
    let motionOff = false;
    try {
      const saved = localStorage.getItem('ccb-motion-off');
      motionOff = saved === 'true' || saved === '1';
    } catch { /* Storage may be unavailable in private browsing. */ }
    const toggleButtons = [...document.querySelectorAll('button[data-motion-toggle]')];
    const revealElements = [...document.querySelectorAll('[data-reveal]')];
    const counterElements = [...document.querySelectorAll('[data-count]')];
    const activeCounters = new Set();
    const pointerControllers = [];
    let revealObserver;
    let countObserver;

    // CSS only hides unrevealed content when this enhancement class is present.
    function configureReveals() {
      revealObserver?.disconnect();
      if (reducedMotion.matches || motionOff || !('IntersectionObserver' in window)) {
        document.documentElement.classList.remove('motion-ready');
        revealElements.forEach(element => element.classList.add('is-visible'));
        return;
      }
      document.documentElement.classList.add('motion-ready');
      revealObserver = new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-visible');
          revealObserver.unobserve(entry.target);
        });
      }, { threshold: 0.08, rootMargin: '0px 0px 24px 0px' });
      revealElements.forEach(element => {
        if (!element.classList.contains('is-visible')) revealObserver.observe(element);
      });
    }

    // Change only the numeric text node: icons, units, and nested markup survive.
    function counterTarget(element) {
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        const match = node.nodeValue.match(/-?\d[\d,]*(?:\.\d+)?/);
        if (!match) continue;
        const value = Number(match[0].replaceAll(',', ''));
        if (!Number.isFinite(value)) continue;
        return { node, original: node.nodeValue, value, match, decimals: match[0].split('.')[1]?.length || 0 };
      }
      return null;
    }

    function animateCounter(element) {
      if (element.dataset.countState === 'done') return;
      const target = counterTarget(element);
      if (!target || reducedMotion.matches || motionOff || document.hidden || target.value === 0) {
        element.dataset.countState = 'done';
        return;
      }
      const formatter = new Intl.NumberFormat('en-US', {
        minimumFractionDigits: target.decimals,
        maximumFractionDigits: target.decimals,
        useGrouping: target.match[0].includes(','),
      });
      const start = performance.now();
      const counter = { frame: 0, finish: null };
      let lastPaint = 0;
      element.dataset.countState = 'running';
      counter.finish = () => {
        cancelAnimationFrame(counter.frame);
        target.node.nodeValue = target.original;
        element.dataset.countState = 'done';
        activeCounters.delete(counter);
      };
      const tick = now => {
        if (reducedMotion.matches || motionOff || document.hidden || !element.isConnected) {
          counter.finish();
          return;
        }
        const progress = clamp((now - start) / 1000, 0, 1);
        if (progress >= 1) {
          counter.finish();
          return;
        }
        if (now - lastPaint >= frameInterval) {
          const eased = 1 - Math.pow(1 - progress, 3);
          const number = formatter.format(target.value * eased);
          target.node.nodeValue = target.original.slice(0, target.match.index) + number + target.original.slice(target.match.index + target.match[0].length);
          lastPaint = now;
        }
        counter.frame = requestAnimationFrame(tick);
      };
      activeCounters.add(counter);
      counter.frame = requestAnimationFrame(tick);
    }

    function configureCounters() {
      countObserver?.disconnect();
      if (reducedMotion.matches || motionOff || !('IntersectionObserver' in window)) {
        activeCounters.forEach(counter => counter.finish());
        counterElements.forEach(element => { element.dataset.countState = 'done'; });
        return;
      }
      countObserver = new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (!entry.isIntersecting) return;
          animateCounter(entry.target);
          countObserver.unobserve(entry.target);
        });
      }, { threshold: 0.4 });
      counterElements.forEach(element => {
        if (element.dataset.countState !== 'done') countObserver.observe(element);
      });
    }

    function pointerMotion(shell) {
      let frame = 0;
      let nextX = 0;
      let nextY = 0;
      const reset = () => {
        cancelAnimationFrame(frame);
        frame = 0;
        shell.style.setProperty('--pointer-x', '0');
        shell.style.setProperty('--pointer-y', '0');
      };
      shell.addEventListener('pointermove', event => {
        if (reducedMotion.matches || motionOff || !finePointer.matches || event.pointerType === 'touch') return;
        const bounds = shell.getBoundingClientRect();
        nextX = clamp(((event.clientX - bounds.left) / Math.max(1, bounds.width) - 0.5) * 2, -1, 1);
        nextY = clamp(((event.clientY - bounds.top) / Math.max(1, bounds.height) - 0.5) * 2, -1, 1);
        if (frame) return;
        frame = requestAnimationFrame(() => {
          shell.style.setProperty('--pointer-x', nextX.toFixed(3));
          shell.style.setProperty('--pointer-y', nextY.toFixed(3));
          frame = 0;
        });
      }, { passive: true });
      shell.addEventListener('pointerleave', reset);
      reset();
      return { reset };
    }

    function updateToggleButtons() {
      document.documentElement.classList.toggle('motion-off', motionOff);
      toggleButtons.forEach(button => {
        button.type = 'button';
        button.disabled = reducedMotion.matches;
        button.textContent = reducedMotion.matches ? 'Motion reduced' : motionOff ? 'Resume motion' : 'Pause motion';
        button.setAttribute('aria-pressed', String(motionOff || reducedMotion.matches));
        button.setAttribute('aria-label', reducedMotion.matches ? 'Motion is reduced by your device preference' : motionOff ? 'Resume decorative motion' : 'Pause decorative motion');
      });
    }

    updateToggleButtons();
    configureReveals();
    configureCounters();
    document.querySelectorAll('.motion-shell').forEach(shell => pointerControllers.push(pointerMotion(shell)));

    function updatePreferences() {
      updateToggleButtons();
      configureReveals();
      configureCounters();
      pointerControllers.forEach(controller => controller.reset());
    }
    toggleButtons.forEach(button => button.addEventListener('click', () => {
      if (reducedMotion.matches) return;
      motionOff = !motionOff;
      try { localStorage.setItem('ccb-motion-off', String(motionOff)); } catch { /* The current page still honours the choice. */ }
      updatePreferences();
    }));
    reducedMotion.addEventListener('change', updatePreferences);
    finePointer.addEventListener('change', () => pointerControllers.forEach(controller => controller.reset()));
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) activeCounters.forEach(counter => counter.finish());
    });
    window.addEventListener('pagehide', () => {
      activeCounters.forEach(counter => counter.finish());
      pointerControllers.forEach(controller => controller.reset());
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialise, { once: true });
  else initialise();
})();

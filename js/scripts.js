// Script for handling card interactions and general page logic
document.addEventListener('DOMContentLoaded', () => {
    const cards = document.querySelectorAll('.card');
    const container = document.querySelector('.card-container');

    if (cards.length === 0) {
        console.warn("No cards found in the container.");
        return;
    }

    // Add click listeners to all buttons within the cards
    document.querySelectorAll('.btn').forEach(button => {
        button.addEventListener('click', (e) => {
            const action = e.target.textContent.trim();
            console.log(`Button clicked: ${action}`);
            alert(`Action triggered for card: ${action}. (Functionality needs implementation in scripts/scripts.js)`);
        });
    });

    // Example of initializing a feature on load
    console.log("Card section loaded successfully.");
});
/**
 * Onboarding Management Logic
 */
document.addEventListener('DOMContentLoaded', function() {
    // Event delegation for radio button changes in modals
    document.addEventListener('change', function(e) {
        if (e.target.name === 'action' && e.target.classList.contains('btn-check')) {
            // Extract the PK from the ID (e.g., "reject123" -> "123")
            const onboardingId = e.target.id.replace('reject', '').replace('approve', '');
            const reasonDiv = document.getElementById('rejectionReasonDiv' + onboardingId);

            if (reasonDiv) {
                const bsCollapse = bootstrap.Collapse.getOrCreateInstance(reasonDiv, { toggle: false });
                if (e.target.value === 'reject') {
                    bsCollapse.show();
                } else if (e.target.value === 'approve') {
                    bsCollapse.hide();
                }
            }
        }
    });
});

# posthoc.R - tukey_posthoc(anova_model, confidence_level = 0.95)
# Returns a data.frame of pairwise comparisons with Tukey-adjusted p-values.

tukey_posthoc <- function(anova_model, confidence_level = 0.95) {
  if (!inherits(anova_model, "aov")) stop("`anova_model` must be a one-way aov model")
  if (!is.numeric(confidence_level) || length(confidence_level) != 1 ||
      confidence_level <= 0 || confidence_level >= 1) {
    stop("`confidence_level` must be a number between 0 and 1")
  }
  m <- stats::TukeyHSD(anova_model, conf.level = confidence_level)[[1]]
  data.frame(comparison = rownames(m), difference = m[, "diff"],
             lower = m[, "lwr"], upper = m[, "upr"], adjusted_p_value = m[, "p adj"],
             row.names = NULL, stringsAsFactors = FALSE)
}

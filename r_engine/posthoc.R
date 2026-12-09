#1. ANOVA: البرنامج هيختبر هل فيه فرق معنوي بين المجموعات.
#2. Post Hoc (Tukey): لو فيه فرق معنوي، هيحدد الفرق بين أنهي مجموعات بالضبط.
#3. النتائج: هيعرض المقارنات والـ P-value والرسم البياني.


# Input handling for VS Code / RStudio

if (!interactive()) {
  stdin_con <- file("stdin")
  open(stdin_con)
}

ask <- function(prompt) {
  if (interactive()) {
    readline(prompt)
  } else {
    cat(prompt)
    trimws(readLines(stdin_con, n = 1))
  }
}

# ==============================
# Choose Input Method
# ==============================

cat("\n===== POST HOC ANALYSIS =====\n")
cat("1. Manual Data Input\n")
cat("2. Import Data from CSV\n")

choice <- ask("Choose input method (1 or 2): ")

while (!(choice %in% c("1", "2"))) {
  cat("Invalid choice! Try again.\n")
  choice <- ask("Choose input method (1 or 2): ")
}

# ==============================
# Read Data
# ==============================

if (choice == "1") {

  cat("\nEnter group names separated by commas.\n")
  groups <- strsplit(ask("Groups: "), ",")[[1]]
  groups <- trimws(groups)

  data_values <- c()
  group_labels <- c()

  for (g in groups) {

    cat("\nGroup:", g, "\n")

    values <- as.numeric(
      strsplit(ask("Enter values separated by commas: "), ",")[[1]]
    )

    data_values <- c(data_values, values)
    group_labels <- c(group_labels, rep(g, length(values)))
  }

  mydata <- data.frame(
    Score = data_values,
    Group = as.factor(group_labels)
  )

} else {

  filename <- ask("Enter CSV file path: ")

  mydata <- read.csv(filename)

  cat("\nAvailable columns:\n")
  print(names(mydata))

  group_col <- ask("Enter group column name: ")
  value_col <- ask("Enter numeric column name: ")

  mydata <- data.frame(
    Score = as.numeric(mydata[[value_col]]),
    Group = as.factor(mydata[[group_col]])
  )
}

# ==============================
# Data Validation
# ==============================

mydata <- na.omit(mydata)

if (nlevels(mydata$Group) < 2) {
  stop("Error: At least two groups are required.")
}

if (any(table(mydata$Group) < 2)) {
  stop("Error: Each group must contain at least two observations.")
}

cat("\n===== DATA SUMMARY =====\n")
print(summary(mydata))

# ==============================
# One Way ANOVA
# ==============================

model <- aov(Score ~ Group, data = mydata)

cat("\n===== ANOVA RESULTS =====\n")
anova_result <- summary(model)
print(anova_result)

p_value <- anova_result[[1]][["Pr(>F)"]][1]

# ==============================
# Post Hoc Test
# ==============================

if (!is.na(p_value) && p_value < 0.05) {

  cat("\nSignificant difference found!")
  cat("\nPerforming Tukey HSD...\n")

  posthoc_result <- TukeyHSD(model)

  cat("\n===== TUKEY HSD RESULTS =====\n")
  print(posthoc_result)

  # Plot results
  plot(
    posthoc_result,
    main = "Post Hoc Analysis - Tukey HSD"
  )

} else {

  cat("\nNo significant difference found.")
  cat("\nPost Hoc test is not necessary.\n")
}

cat("\n===== ANALYSIS COMPLETED =====\n")

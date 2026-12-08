
# ==========================================
# علشان الكود يشتغل علي vs
# ==========================================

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

# ==========================================
# 1. Manual Data Input / CSV File
# ==========================================

cat("\n========== ONE-WAY ANOVA ==========\n")
cat("1. Manual Data Input\n")
cat("2. Import Data from CSV\n")

choice <- ask("Choose input method (1 or 2): ")

# ==========================================
# Manual Input
# ==========================================

if (choice == "1") {

  n <- suppressWarnings(
    as.integer(ask("\nEnter number of groups: "))
  )

  if (is.na(n) || n < 2) {
    stop("You need at least 2 groups!")
  }

  groups <- list()

  for (i in 1:n) {

    cat("\nGroup", i, "\n")

    group_name <- ask("Enter group name: ")

    if (group_name == "" || group_name %in% names(groups)) {
      stop("Invalid or duplicated group name!")
    }

    values_input <- ask(
      "Enter values separated by commas (e.g. 10,12,14): "
    )

    values <- suppressWarnings(
      as.numeric(trimws(strsplit(values_input, ",")[[1]]))
    )

    if (length(values) < 2 || any(is.na(values))) {
      stop("Invalid input! Enter at least 2 numeric values.")
    }

    groups[[group_name]] <- values
  }

  data <- data.frame(
    Value = unlist(groups),
    Group = factor(
      rep(names(groups), lengths(groups))
    )
  )

# ==========================================
# CSV Input
# ==========================================

} else if (choice == "2") {

  if (interactive()) {
    path <- file.choose()
  } else {
    path <- ask("Enter CSV file path: ")
  }

  df <- read.csv(path)

  cat("\nAvailable Columns:\n")
  print(names(df))

  group_column <- ask("\nEnter Group column name: ")
  value_column <- ask("Enter Value column name: ")

  if (!group_column %in% names(df)) {
    stop("Group column not found!")
  }

  if (!value_column %in% names(df)) {
    stop("Value column not found!")
  }

  if (!is.numeric(df[[value_column]])) {
    stop("Value column must be numeric!")
  }

  valid_rows <- complete.cases(
    df[[group_column]],
    df[[value_column]]
  )

  data <- data.frame(
    Value = df[[value_column]][valid_rows],
    Group = factor(df[[group_column]][valid_rows])
  )

} else {

  stop("Invalid choice! Please choose 1 or 2.")

}

# ==========================================
# 2. Display Data
# ==========================================

cat("\n========== DATA ==========\n")
print(data)

cat("\nGroup Means:\n")
print(aggregate(Value ~ Group, data, mean))

# ==========================================
# 3. Data Validation
# ==========================================

if (length(unique(data$Group)) < 2) {
  stop("ANOVA requires at least 2 groups!")
}

if (any(table(data$Group) < 2)) {
  stop("Each group must contain at least 2 observations!")
}

if (nrow(data) <= length(unique(data$Group))) {
  stop("Not enough observations to perform ANOVA!")
}

# ==========================================
# 4. One-Way ANOVA
# ==========================================

anova_model <- aov(Value ~ Group, data = data)

anova_result <- summary(anova_model)

cat("\n========== ANOVA TABLE ==========\n")
print(anova_result)

# ==========================================
# 5. Extract F-Statistic and P-Value
# ==========================================

f_value <- anova_result[[1]][["F value"]][1]
p_value <- anova_result[[1]][["Pr(>F)"]][1]

cat("\n========== RESULTS ==========\n")

cat("F-Statistic:", f_value, "\n")
cat("P-Value:", p_value, "\n")

# ==========================================
# 6. Hypothesis Testing
# ==========================================

alpha <- 0.05

cat("\nSignificance Level:", alpha, "\n")

cat("\nH0: All group means are equal.\n")
cat("H1: At least one group mean is different.\n")

if (p_value < alpha) {

  cat("\nResult: Reject H0\n")
  cat("There is a statistically significant difference between groups.\n")

} else {

  cat("\nResult: Fail to Reject H0\n")
  cat("There is no statistically significant evidence of a difference between groups.\n")

}


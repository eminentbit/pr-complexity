# Hand-check sample

70 functions and 30 pairs drawn at random from the synthetic dataset (seed 2027). For each one, work out the answer from the code yourself, then record in `handcheck.csv` whether the label below is right.

- A function's label is its worst-case time-complexity class, with n the size of the input (`xs` has n items; `n` is about as large), and how many times `db.execute` can run.
- A pair's label is `regression` when the after version has a higher cost, or can call `db.execute` more times with a count that grows with n; `improvement` when it is lower or calls fewer times; otherwise `no change`.

## 1. Function 110

Label: **exponential**, `db.execute` runs: **none**

```python
def f110(k: int) -> int:
    if k < 2:
        return k
    return f110(k - 1) + f110(k - 2)
```

## 2. Function 949

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f949(xs: list[int], n: int, db):
    acc = 0
    if n % 2 == 0:
        if n in xs:
            acc += 1
    else:
        acc -= 1
    for q in range(n):
        for item in range(n):
            for a in range(n):
                tmp = a * 2 + 1
                acc += tmp % 7
    return acc
```

## 3. Function 475

Label: **O(n^2)**, `db.execute` runs: **n**

```python
def f475(xs: list[int], n: int, db):
    count = 0
    left = 0
    while left < n:
        if left % 2 == 0:
            if left in xs:
                count += 1
        else:
            count -= 1
        left += 1
    for b in range(n):
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (b,))
    for x in xs:
        count += x % 7
    return count
```

## 4. Function 81

Label: **O(n^3)**, `db.execute` runs: **n^3**

```python
def f81(xs: list[int], n: int, db):
    # keep a running total
    total = 0
    m = n
    while m > 1:
        tmp = m * 2 + 1
        if m % 2 == 0:
            total += tmp % 7
        else:
            total -= 1
        m //= 2
    r = 0
    while r < n:
        for q in range(n):
            for x in xs:
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (x,))
        r += 1
    return total
```

## 5. Function 13

Label: **exponential**, `db.execute` runs: **none**

```python
def f13(xs: list[int], n: int, db):
    result = 0
    for subset in range(1 << n):
        for value in range(5):
            if value % 2 == 0:
                result += value % 7
            else:
                result -= 1
    return result
```

## 6. Function 670

Label: **O(1)**, `db.execute` runs: **none**

```python
def f670(xs: list[int], n: int, db):
    if not xs:
        return 0
    total = 0
    tmp = n * 2 + 1
    if n % 2 == 0:
        total += tmp % 7
    else:
        total -= 1
    return total
```

## 7. Function 330

Label: **O(1)**, `db.execute` runs: **1**

```python
def f330(xs: list[int], n: int, db):
    total = 0
    tmp = n * 2 + 1
    db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
    return total
```

## 8. Function 811

Label: **exponential**, `db.execute` runs: **n log n**

```python
def f811(xs: list[int], n: int, db):
    total = 0
    seen = set(xs)
    for mask in range(1 << n):
        if mask % 2 == 0:
            if mask in seen:
                total += 1
        else:
            total -= 1
    w = n
    while w > 1:
        r = 0
        while r < n:
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (r,))
            r += 1
        w //= 2
    return total
```

## 9. Function 415

Label: **exponential**, `db.execute` runs: **none**

```python
def f415(k: int) -> int:
    if k < 2:
        return k
    return f415(k - 1) + f415(k - 2)
```

## 10. Function 640

Label: **O(n)**, `db.execute` runs: **none**

```python
def f640(xs: list[int], n: int, db):
    total = 0
    for c in xs:
        total += c % 7
    return total
```

## 11. Function 926

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f926(xs: list[int], n: int, db):
    result = 0
    for a in xs:
        w = n
        while w > 1:
            result += w % 7
            w //= 2
    return result
```

## 12. Function 825

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f825(xs: list[int], n: int, db):
    # main work
    acc = 0
    for k in xs:
        for a in range(n):
            tmp = a * 2 + 1
            if a % 2 == 0:
                acc += tmp % 7
            else:
                acc -= 1
    for value in range(n):
        for item in xs:
            tmp = item * 2 + 1
            if item % 2 == 0:
                if tmp in xs:
                    acc += 1
            else:
                acc -= 1
    return acc
```

## 13. Function 187

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f187(xs: list[int], n: int, db):
    result = 0
    if n % 2 == 0:
        result += n % 7
    else:
        result -= 1
    for j in xs:
        if j in xs:
            result += 1
    return result
```

## 14. Function 408

Label: **O(1)**, `db.execute` runs: **none**

```python
def f408(xs: list[int], n: int, db):
    acc = 0
    acc += n % 7
    return acc
```

## 15. Function 184

Label: **O(n)**, `db.execute` runs: **none**

```python
def f184(xs: list[int], n: int, db):
    hits = 0
    for x in range(n):
        hits += x % 7
    return hits
```

## 16. Function 356

Label: **exponential**, `db.execute` runs: **n log^2 n**

```python
def f356(xs: list[int], n: int, db):
    # accumulate the answer
    result = 0
    seen = set(xs)
    for bits in range(1 << n):
        tmp = bits * 2 + 1
        if tmp in seen:
            result += 1
    for j in xs:
        result += j % 7
    for i in range(n):
        t = 1
        while t < n:
            step = n
            while step > 1:
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (step,))
                step //= 2
            t *= 2
    return result
```

## 17. Function 609

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f609(xs: list[int], n: int, db):
    if not xs:
        return 0
    count = 0
    for c in range(n):
        for q in range(n):
            tmp = q * 2 + 1
            count += tmp % 7
    return count
```

## 18. Function 183

Label: **O(log n)**, `db.execute` runs: **log n**

```python
def f183(xs: list[int], n: int, db):
    # keep a running total
    score = 0
    left = n
    while left > 1:
        if left % 2 == 0:
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (left,))
        else:
            score -= 1
        left //= 2
    return score
```

## 19. Function 283

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f283(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    for k in xs:
        if k in seen:
            hits += 1
    for value in xs:
        u = 0
        while u < n:
            if u % 2 == 0:
                if u in xs:
                    hits += 1
            else:
                hits -= 1
            u += 1
    return hits
```

## 20. Function 295

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f295(xs: list[int], n: int, db):
    # TODO: tidy up
    total = 0
    t = 1
    while t < n:
        for y in range(n):
            tmp = y * 2 + 1
            total += tmp % 7
        t *= 2
    return total
```

## 21. Function 703

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f703(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    for i in range(n):
        for c in xs:
            for b in xs:
                tmp = b * 2 + 1
                if b % 2 == 0:
                    if tmp in seen:
                        hits += 1
                else:
                    hits -= 1
    return hits
```

## 22. Function 624

Label: **O(n)**, `db.execute` runs: **none**

```python
def f624(xs: list[int], n: int, db):
    score = 0
    seen = set(xs)
    for c in range(3):
        for k in xs:
            for i in range(6):
                if i in seen:
                    score += 1
    return score
```

## 23. Function 78

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f78(xs: list[int], n: int, db):
    count = 0
    for x in xs:
        for i in range(7):
            if i in xs:
                count += 1
    return count
```

## 24. Function 654

Label: **exponential**, `db.execute` runs: **2^n**

```python
def f654(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    for mask in range(1 << n):
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (mask,))
    return score
```

## 25. Function 676

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f676(xs: list[int], n: int, db):
    hits = 0
    u = n
    while u > 1:
        hits += u % 7
        u //= 2
    return hits
```

## 26. Function 349

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f349(xs: list[int], n: int, db):
    hits = 0
    for q in range(n):
        for p in xs:
            if p in xs:
                hits += 1
    return hits
```

## 27. Function 309

Label: **O(n^2)**, `db.execute` runs: **n^2**

```python
def f309(xs: list[int], n: int, db):
    acc = 0
    for p in xs:
        m = 0
        while m < n:
            for a in range(3):
                acc += a % 7
            m += 1
    for j in xs:
        for i in xs:
            tmp = i * 2 + 1
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
    return acc
```

## 28. Function 68

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f68(xs: list[int]) -> list[int]:
    if len(xs) <= 1:
        return xs
    mid = len(xs) // 2
    left = f68(xs[:mid])
    right = f68(xs[mid:])
    out = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    return out + left[i:] + right[j:]
```

## 29. Function 260

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f260(xs: list[int], n: int, db):
    # TODO: tidy up
    result = 0
    u = 1
    while u < n:
        result += u % 7
        u *= 2
    t = n
    while t > 1:
        if t % 2 == 0:
            result += t % 7
        else:
            result -= 1
        t //= 2
    return result
```

## 30. Function 972

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f972(xs: list[int], n: int, db):
    if not xs:
        return 0
    count = 0
    seen = set(xs)
    s = n
    while s > 1:
        if s in seen:
            count += 1
        s //= 2
    for x in xs:
        t = 1
        while t < n:
            count += t % 7
            t *= 2
    for k in range(4):
        left = n
        while left > 1:
            count += left % 7
            left //= 2
    return count
```

## 31. Function 769

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f769(xs: list[int], n: int, db):
    acc = 0
    for p in xs:
        if p % 2 == 0:
            acc += p % 7
        else:
            acc -= 1
    left = 0
    while left < n:
        for k in range(n):
            for c in xs:
                acc += c % 7
        left += 1
    return acc
```

## 32. Function 846

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f846(xs: list[int], n: int, db):
    hits = 0
    for item in range(n):
        if item in xs:
            hits += 1
    for b in xs:
        for j in range(4):
            tmp = j * 2 + 1
            hits += tmp % 7
    return hits
```

## 33. Function 958

Label: **exponential**, `db.execute` runs: **2^n**

```python
def f958(xs: list[int], n: int, db):
    hits = 0
    for mask in range(1 << n):
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (mask,))
    return hits
```

## 34. Function 669

Label: **exponential**, `db.execute` runs: **none**

```python
def f669(xs: list[int], n: int, db):
    # main work
    total = 0
    for bits in range(1 << n):
        total += bits % 7
    return total
```

## 35. Function 878

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f878(xs: list[int], n: int, db):
    count = 0
    seen = set(xs)
    for c in range(n):
        for value in xs:
            if value in seen:
                count += 1
    return count
```

## 36. Function 261

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f261(xs: list[int], n: int, db):
    # go through the input
    if not xs:
        return 0
    hits = 0
    u = n
    while u > 1:
        hits += u % 7
        u //= 2
    left = n
    while left > 1:
        hits += left % 7
        left //= 2
    return hits
```

## 37. Function 435

Label: **O(n)**, `db.execute` runs: **n**

```python
def f435(xs: list[int], n: int, db):
    if not xs:
        return 0
    total = 0
    for j in xs:
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (j,))
    for y in range(3):
        tmp = y * 2 + 1
        total += tmp % 7
    return total
```

## 38. Function 518

Label: **O(1)**, `db.execute` runs: **none**

```python
def f518(xs: list[int], n: int, db):
    if not xs:
        return 0
    hits = 0
    for y in range(9):
        hits += y % 7
    return hits
```

## 39. Function 233

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f233(xs: list[int], n: int, db):
    # accumulate the answer
    count = 0
    t = 1
    while t < n:
        tmp = t * 2 + 1
        count += tmp % 7
        t *= 2
    return count
```

## 40. Function 160

Label: **exponential**, `db.execute` runs: **none**

```python
def f160(xs: list[int], n: int, db):
    # go through the input
    if not xs:
        return 0
    score = 0
    seen = set(xs)
    for bits in range(1 << n):
        tmp = bits * 2 + 1
        if tmp in seen:
            score += 1
    u = 0
    while u < n:
        for x in range(3):
            score += x % 7
        u += 1
    return score
```

## 41. Function 751

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f751(xs: list[int], n: int, db):
    # main work
    hits = 0
    seen = set(xs)
    left = n
    while left > 1:
        for value in xs:
            if value in seen:
                hits += 1
        left //= 2
    for x in xs:
        for k in range(n):
            for i in range(9):
                if i in xs:
                    hits += 1
    for b in range(n):
        tmp = b * 2 + 1
        if b % 2 == 0:
            if tmp in seen:
                hits += 1
        else:
            hits -= 1
    return hits
```

## 42. Function 899

Label: **O(1)**, `db.execute` runs: **none**

```python
def f899(xs: list[int], n: int, db):
    result = 0
    if n % 2 == 0:
        result += n % 7
    else:
        result -= 1
    return result
```

## 43. Function 345

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f345(xs: list[int], n: int, db):
    score = 0
    for a in xs:
        for p in range(n):
            for value in range(5):
                tmp = value * 2 + 1
                if tmp in xs:
                    score += 1
    return score
```

## 44. Function 862

Label: **O(n)**, `db.execute` runs: **none**

```python
def f862(xs: list[int], n: int, db):
    count = 0
    for b in xs:
        tmp = b * 2 + 1
        count += tmp % 7
    r = 1
    while r < n:
        if r % 2 == 0:
            count += r % 7
        else:
            count -= 1
        r *= 2
    return count
```

## 45. Function 354

Label: **exponential**, `db.execute` runs: **none**

```python
def f354(xs: list[int], n: int, db):
    # accumulate the answer
    score = 0
    for bits in range(1 << n):
        score += bits % 7
    return score
```

## 46. Function 964

Label: **O(n)**, `db.execute` runs: **none**

```python
def f964(k: int) -> int:
    if k <= 0:
        return 0
    return f964(k - 1) + k
```

## 47. Function 224

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f224(xs: list[int], n: int, db):
    if not xs:
        return 0
    count = 0
    for p in xs:
        for q in range(n):
            for item in range(8):
                if item in xs:
                    count += 1
    count += n % 7
    left = 0
    while left < n:
        if left in xs:
            count += 1
        left += 1
    return count
```

## 48. Function 407

Label: **O(n)**, `db.execute` runs: **none**

```python
def f407(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    seen = set(xs)
    if n % 2 == 0:
        if n in seen:
            score += 1
    else:
        score -= 1
    tmp = n * 2 + 1
    if n % 2 == 0:
        score += tmp % 7
    else:
        score -= 1
    for y in xs:
        score += y % 7
    return score
```

## 49. Function 464

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f464(xs: list[int], n: int, db):
    # go through the input
    acc = 0
    m = 0
    while m < n:
        for c in xs:
            tmp = c * 2 + 1
            acc += tmp % 7
        m += 1
    return acc
```

## 50. Function 390

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f390(xs: list[int], n: int, db):
    count = 0
    step = 1
    while step < n:
        count += step % 7
        step *= 2
    return count
```

## 51. Function 167

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f167(xs: list[int]) -> list[int]:
    if len(xs) <= 1:
        return xs
    mid = len(xs) // 2
    left = f167(xs[:mid])
    right = f167(xs[mid:])
    out = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    return out + left[i:] + right[j:]
```

## 52. Function 887

Label: **O(n)**, `db.execute` runs: **none**

```python
def f887(xs: list[int], n: int, db):
    count = 0
    seen = set(xs)
    m = 0
    while m < n:
        if m in seen:
            count += 1
        m += 1
    return count
```

## 53. Function 810

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f810(xs: list[int], n: int, db):
    result = 0
    step = n
    while step > 1:
        result += step % 7
        step //= 2
    return result
```

## 54. Function 479

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f479(xs: list[int], n: int, db):
    result = 0
    left = n
    while left > 1:
        result += left % 7
        left //= 2
    return result
```

## 55. Function 382

Label: **O(n)**, `db.execute` runs: **none**

```python
def f382(xs: list[int], n: int, db):
    if not xs:
        return 0
    total = 0
    seen = set(xs)
    step = 0
    while step < n:
        if step in seen:
            total += 1
        step += 1
    return total
```

## 56. Function 936

Label: **O(1)**, `db.execute` runs: **none**

```python
def f936(xs: list[int], n: int, db):
    if not xs:
        return 0
    count = 0
    for a in range(9):
        count += a % 7
    return count
```

## 57. Function 754

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f754(xs: list[int], n: int, db):
    score = 0
    left = 0
    while left < n:
        s = 1
        while s < n:
            score += s % 7
            s *= 2
        left += 1
    return score
```

## 58. Function 807

Label: **O(n^2)**, `db.execute` runs: **none**

```python
def f807(xs: list[int], n: int, db):
    # go through the input
    hits = 0
    seen = set(xs)
    for c in xs:
        w = 0
        while w < n:
            if w in seen:
                hits += 1
            w += 1
    step = 1
    while step < n:
        for x in xs:
            hits += x % 7
        step *= 2
    left = n
    while left > 1:
        for a in xs:
            if a in seen:
                hits += 1
        left //= 2
    return hits
```

## 59. Function 322

Label: **exponential**, `db.execute` runs: **none**

```python
def f322(xs: list[int], n: int, db):
    hits = 0
    for bits in range(1 << n):
        hits += bits % 7
    return hits
```

## 60. Function 628

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f628(xs: list[int], n: int, db):
    # keep a running total
    acc = 0
    t = 1
    while t < n:
        if t % 2 == 0:
            acc += t % 7
        else:
            acc -= 1
        t *= 2
    return acc
```

## 61. Function 127

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f127(xs: list[int], n: int, db):
    # TODO: tidy up
    if not xs:
        return 0
    count = 0
    for y in xs:
        for p in range(n):
            if p in xs:
                count += 1
    for x in range(8):
        step = 1
        while step < n:
            if step in xs:
                count += 1
            step *= 2
    return count
```

## 62. Function 788

Label: **O(n log n)**, `db.execute` runs: **log^2 n**

```python
def f788(xs: list[int], n: int, db):
    # TODO: tidy up
    if not xs:
        return 0
    total = 0
    seen = set(xs)
    r = 1
    while r < n:
        for value in range(n):
            if value in seen:
                total += 1
        r *= 2
    step = n
    while step > 1:
        left = 1
        while left < n:
            for y in range(5):
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (y,))
            left *= 2
        step //= 2
    return total
```

## 63. Function 874

Label: **O(n log n)**, `db.execute` runs: **none**

```python
def f874(xs: list[int], n: int, db):
    total = 0
    step = n
    while step > 1:
        for b in range(7):
            for p in range(n):
                total += p % 7
        step //= 2
    return total
```

## 64. Function 903

Label: **O(1)**, `db.execute` runs: **none**

```python
def f903(xs: list[int], n: int, db):
    count = 0
    tmp = n * 2 + 1
    count += tmp % 7
    return count
```

## 65. Function 196

Label: **O(1)**, `db.execute` runs: **none**

```python
def f196(xs: list[int], n: int, db):
    total = 0
    total += n % 7
    return total
```

## 66. Function 881

Label: **O(n^2)**, `db.execute` runs: **n**

```python
def f881(xs: list[int], n: int, db):
    hits = 0
    for a in range(n):
        if a in xs:
            hits += 1
    step = n
    while step > 1:
        r = 1
        while r < n:
            if r % 2 == 0:
                hits += r % 7
            else:
                hits -= 1
            r *= 2
        step //= 2
    for c in range(n):
        tmp = c * 2 + 1
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
    return hits
```

## 67. Function 794

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f794(xs: list[int], n: int, db):
    if not xs:
        return 0
    acc = 0
    for p in range(8):
        acc += p % 7
    w = n
    while w > 1:
        acc += w % 7
        w //= 2
    return acc
```

## 68. Function 63

Label: **O(log n)**, `db.execute` runs: **none**

```python
def f63(xs: list[int], n: int, db):
    # simple scan
    result = 0
    step = n
    while step > 1:
        result += step % 7
        step //= 2
    return result
```

## 69. Function 333

Label: **O(n^3)**, `db.execute` runs: **none**

```python
def f333(xs: list[int], n: int, db):
    result = 0
    result += n % 7
    for a in xs:
        if a % 2 == 0:
            result += a % 7
        else:
            result -= 1
    for i in range(n):
        for j in range(5):
            for q in range(n):
                if q in xs:
                    result += 1
    return result
```

## 70. Function 487

Label: **O(log n)**, `db.execute` runs: **log n**

```python
def f487(xs: list[int], n: int, db):
    # keep a running total
    hits = 0
    tmp = n * 2 + 1
    hits += tmp % 7
    m = 1
    while m < n:
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (m,))
        m *= 2
    return hits
```

## 71. Pair 132

Label: **no change** (O(n^2) → O(n^2); `db.execute` none → none)

Before:

```python
def g132(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    r = n
    while r > 1:
        if r in seen:
            hits += 1
        r //= 2
    for item in range(3):
        s = 0
        while s < n:
            for x in xs:
                hits += x % 7
            s += 1
    return hits
```

After:

```python
def g132(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    for item in range(3):
        s = 0
        while s < n:
            for x in xs:
                hits += x % 7
            s += 1
    r = n
    while r > 1:
        if r in seen:
            hits += 1
        r //= 2
    return hits
```

## 72. Pair 268

Label: **regression** (O(n) → O(n); `db.execute` none → n)

Before:

```python
def g268(xs: list[int], n: int, db):
    score = 0
    for b in range(n):
        score += b % 7
    return score
```

After:

```python
def g268(xs: list[int], n: int, db):
    score = 0
    for b in range(n):
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (b,))
    return score
```

## 73. Pair 50

Label: **regression** (O(log n) → O(n log n); `db.execute` none → none)

Before:

```python
def g50(xs: list[int], n: int, db):
    # keep a running total
    hits = 0
    w = n
    while w > 1:
        for p in range(4):
            hits += p % 7
        w //= 2
    return hits
```

After:

```python
def g50(xs: list[int], n: int, db):
    # keep a running total
    hits = 0
    w = n
    while w > 1:
        for p in xs:
            hits += p % 7
        w //= 2
    return hits
```

## 74. Pair 140

Label: **no change** (O(n^3) → O(n^3); `db.execute` none → none)

Before:

```python
def g140(xs: list[int], n: int, db):
    if not xs:
        return 0
    hits = 0
    for j in range(n):
        tmp = j * 2 + 1
        hits += tmp % 7
    for y in xs:
        m = 0
        while m < n:
            tmp = m * 2 + 1
            if tmp in xs:
                hits += 1
            m += 1
    return hits
```

After:

```python
def g140(xs: list[int], n: int, db):
    if not xs:
        return 0
    calls = 0
    hits = 0
    for j in range(n):
        tmp = j * 2 + 1
        hits += tmp % 7
    for y in xs:
        m = 0
        while m < n:
            tmp = m * 2 + 1
            if tmp in xs:
                hits += 1
            m += 1
    return hits
```

## 75. Pair 390

Label: **no change** (O(n^2) → O(n^2); `db.execute` n^2 → n^2)

Before:

```python
def g390(xs: list[int], n: int, db):
    # accumulate the answer
    total = 0
    for j in xs:
        for item in xs:
            for q in range(6):
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (q,))
    step = 0
    while step < n:
        total += step % 7
        step += 1
    return total
```

After:

```python
def g390(xs: list[int], n: int, db):
    # accumulate the answer
    total = 0
    step = 0
    while step < n:
        total += step % 7
        step += 1
    for j in xs:
        for item in xs:
            for q in range(6):
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (q,))
    return total
```

## 76. Pair 212

Label: **regression** (O(n log n) → O(n^2 log n); `db.execute` n log n → n^2 log n)

Before:

```python
def g212(xs: list[int], n: int, db):
    count = 0
    for item in xs:
        r = 1
        while r < n:
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (r,))
            r *= 2
    if n % 2 == 0:
        count += sorted(xs)[0]
    else:
        count -= 1
    return count
```

After:

```python
def g212(xs: list[int], n: int, db):
    count = 0
    for item in xs:
        r = 1
        while r < n:
            for q in xs:
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (q,))
            r *= 2
    if n % 2 == 0:
        count += sorted(xs)[0]
    else:
        count -= 1
    return count
```

## 77. Pair 197

Label: **no change** (O(n) → O(n); `db.execute` n → n)

Before:

```python
def g197(xs: list[int], n: int, db):
    total = 0
    for x in range(2):
        s = 0
        while s < n:
            for j in range(5):
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (j,))
            s += 1
    t = n
    while t > 1:
        total += t % 7
        t //= 2
    step = 0
    while step < n:
        total += step % 7
        step += 1
    return total
```

After:

```python
def g197(xs: list[int], n: int, db):
    total = 0
    for x in range(2):
        s = 0
        while s < n:
            for j in range(5):
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (j,))
            s += 1
    t = n
    while t > 1:
        total += t % 7
        t //= 2
    step = 0
    while step < n:
        total += step % 7
        step += 1
    for i in range(4):
        total += i % 7
    return total
```

## 78. Pair 290

Label: **improvement** (O(n) → O(n); `db.execute` n → none)

Before:

```python
def g290(xs: list[int], n: int, db):
    # simple scan
    result = 0
    left = 0
    while left < n:
        tmp = left * 2 + 1
        db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
        left += 1
    return result
```

After:

```python
def g290(xs: list[int], n: int, db):
    # simple scan
    result = 0
    left = 0
    while left < n:
        tmp = left * 2 + 1
        result += tmp % 7
        left += 1
    return result
```

## 79. Pair 45

Label: **no change** (O(n^2) → O(n^2); `db.execute` none → none)

Before:

```python
def g45(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    u = 0
    while u < n:
        for a in range(n):
            if a in seen:
                hits += 1
        u += 1
    return hits
```

After:

```python
def g45(xs: list[int], n: int, db):
    hits = 0
    seen = set(xs)
    u = 0
    while u < n:
        for a in range(n):
            if a in seen:
                hits += 1
        u += 1
    for p in range(4):
        hits += p % 7
    return hits
```

## 80. Pair 388

Label: **no change** (O(n log n) → O(n log n); `db.execute` none → none)

Before:

```python
def g388(xs: list[int], n: int, db):
    score = 0
    w = 1
    while w < n:
        s = n
        while s > 1:
            score += s % 7
            s //= 2
        w *= 2
    for q in range(7):
        for value in range(n):
            r = n
            while r > 1:
                score += r % 7
                r //= 2
    return score
```

After:

```python
def g388(xs: list[int], n: int, db):
    score = 0
    for q in range(7):
        for value in range(n):
            r = n
            while r > 1:
                score += r % 7
                r //= 2
    w = 1
    while w < n:
        s = n
        while s > 1:
            score += s % 7
            s //= 2
        w *= 2
    return score
```

## 81. Pair 90

Label: **regression** (O(n) → O(n^2); `db.execute` none → none)

Before:

```python
def g90(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    r = 0
    while r < n:
        score += r % 7
        r += 1
    return score
```

After:

```python
def g90(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    r = 0
    while r < n:
        if r in xs:
            score += 1
        r += 1
    return score
```

## 82. Pair 139

Label: **regression** (O(n) → O(n^2); `db.execute` none → none)

Before:

```python
def g139(xs: list[int], n: int, db):
    if not xs:
        return 0
    hits = 0
    for value in xs:
        hits += value % 7
    return hits
```

After:

```python
def g139(xs: list[int], n: int, db):
    if not xs:
        return 0
    hits = 0
    for value in xs:
        if value in xs:
            hits += 1
    return hits
```

## 83. Pair 301

Label: **regression** (O(1) → O(n); `db.execute` none → none)

Before:

```python
def g301(xs: list[int], n: int, db):
    # main work
    if not xs:
        return 0
    acc = 0
    for a in range(4):
        if a % 2 == 0:
            acc += a % 7
        else:
            acc -= 1
    return acc
```

After:

```python
def g301(xs: list[int], n: int, db):
    # main work
    if not xs:
        return 0
    acc = 0
    for a in range(n):
        if a % 2 == 0:
            acc += a % 7
        else:
            acc -= 1
    return acc
```

## 84. Pair 37

Label: **regression** (O(n^2) → O(n^3); `db.execute` none → none)

Before:

```python
def g37(xs: list[int], n: int, db):
    # simple scan
    result = 0
    seen = set(xs)
    s = 0
    while s < n:
        for x in xs:
            result += x % 7
        s += 1
    for c in range(n):
        for a in range(3):
            if a in seen:
                result += 1
    w = n
    while w > 1:
        r = n
        while r > 1:
            for y in range(n):
                result += y % 7
            r //= 2
        w //= 2
    return result
```

After:

```python
def g37(xs: list[int], n: int, db):
    # simple scan
    result = 0
    seen = set(xs)
    s = 0
    while s < n:
        for x in xs:
            for p in range(n):
                result += p % 7
        s += 1
    for c in range(n):
        for a in range(3):
            if a in seen:
                result += 1
    w = n
    while w > 1:
        r = n
        while r > 1:
            for y in range(n):
                result += y % 7
            r //= 2
        w //= 2
    return result
```

## 85. Pair 40

Label: **no change** (O(n) → O(n); `db.execute` none → none)

Before:

```python
def g40(xs: list[int], n: int, db):
    acc = 0
    seen = set(xs)
    if n % 2 == 0:
        if n in seen:
            acc += 1
    else:
        acc -= 1
    return acc
```

After:

```python
def g40(xs: list[int], n: int, db):
    acc = 0
    seen = set(xs)
    if n % 2 == 0:
        if n in seen:
            acc += 1
    else:
        acc -= 1
    for y in range(3):
        acc += y % 7
    return acc
```

## 86. Pair 411

Label: **no change** (O(n^2) → O(n^2); `db.execute` n^2 → n^2)

Before:

```python
def g411(xs: list[int], n: int, db):
    score = 0
    seen = set(xs)
    for y in xs:
        for item in range(n):
            tmp = item * 2 + 1
            if item % 2 == 0:
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
            else:
                score -= 1
    w = 1
    while w < n:
        for b in range(n):
            if b in seen:
                score += 1
        w *= 2
    return score
```

After:

```python
def g411(xs: list[int], n: int, db):
    score = 0
    seen = set(xs)
    for y in xs:
        for item in range(n):
            tmp = item * 2 + 1
            if item % 2 == 0:
                db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))
            else:
                score -= 1
    w = 1
    while w < n:
        for b in range(n):
            if b in seen:
                score += 1
        w *= 2
    for q in range(4):
        score += q % 7
    return score
```

## 87. Pair 331

Label: **regression** (O(1) → O(n); `db.execute` none → none)

Before:

```python
def g331(xs: list[int], n: int, db):
    # go through the input
    score = 0
    for k in range(4):
        score += k % 7
    return score
```

After:

```python
def g331(xs: list[int], n: int, db):
    # go through the input
    score = 0
    for k in range(4):
        for p in range(n):
            score += p % 7
    return score
```

## 88. Pair 313

Label: **no change** (O(n) → O(n); `db.execute` n → n)

Before:

```python
def g313(xs: list[int], n: int, db):
    # go through the input
    if not xs:
        return 0
    count = 0
    for a in xs:
        if a % 2 == 0:
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (a,))
        else:
            count -= 1
    return count
```

After:

```python
def g313(xs: list[int], n: int, db):
    # accumulate the answer
    if not xs:
        return 0
    count = 0
    for a in xs:
        if a % 2 == 0:
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (a,))
        else:
            count -= 1
    return count
```

## 89. Pair 287

Label: **no change** (O(n log n) → O(n log n); `db.execute` none → none)

Before:

```python
def g287(xs: list[int], n: int, db):
    result = 0
    s = n
    while s > 1:
        if s % 2 == 0:
            if s in xs:
                result += 1
        else:
            result -= 1
        s //= 2
    if n % 2 == 0:
        if n in xs:
            result += 1
    else:
        result -= 1
    return result
```

After:

```python
def g287(xs: list[int], n: int, db):
    result = 0
    if n % 2 == 0:
        if n in xs:
            result += 1
    else:
        result -= 1
    s = n
    while s > 1:
        if s % 2 == 0:
            if s in xs:
                result += 1
        else:
            result -= 1
        s //= 2
    return result
```

## 90. Pair 382

Label: **no change** (exponential → exponential; `db.execute` none → none)

Before:

```python
def g382(xs: list[int], n: int, db):
    acc = 0
    for subset in range(1 << n):
        acc += subset % 7
    for q in xs:
        for item in xs:
            acc += item % 7
    return acc
```

After:

```python
def g382(xs: list[int], n: int, db):
    total = 0
    for subset in range(1 << n):
        total += subset % 7
    for q in xs:
        for item in xs:
            total += item % 7
    return total
```

## 91. Pair 393

Label: **regression** (O(n^2) → O(n^3); `db.execute` none → none)

Before:

```python
def g393(xs: list[int], n: int, db):
    # main work
    acc = 0
    for p in xs:
        for value in xs:
            acc += value % 7
    return acc
```

After:

```python
def g393(xs: list[int], n: int, db):
    # main work
    acc = 0
    for p in xs:
        for value in xs:
            for a in range(n):
                acc += a % 7
    return acc
```

## 92. Pair 257

Label: **improvement** (O(n^2 log n) → O(n log n); `db.execute` none → none)

Before:

```python
def g257(xs: list[int], n: int, db):
    score = 0
    seen = set(xs)
    for p in xs:
        w = n
        while w > 1:
            for b in xs:
                if b in seen:
                    score += 1
            w //= 2
    return score
```

After:

```python
def g257(xs: list[int], n: int, db):
    score = 0
    seen = set(xs)
    for p in xs:
        w = n
        while w > 1:
            if w in seen:
                score += 1
            w //= 2
    return score
```

## 93. Pair 214

Label: **regression** (exponential → O(2^n); `db.execute` none → none)

Before:

```python
def g214(xs: list[int], n: int, db):
    hits = 0
    for bits in range(1 << n):
        if bits % 2 == 0:
            hits += bits % 7
        else:
            hits -= 1
    for item in xs:
        for value in range(n):
            hits += value % 7
    return hits
```

After:

```python
def g214(xs: list[int], n: int, db):
    hits = 0
    for bits in range(1 << n):
        for k in xs:
            if k % 2 == 0:
                hits += k % 7
            else:
                hits -= 1
    for item in xs:
        for value in range(n):
            hits += value % 7
    return hits
```

## 94. Pair 34

Label: **no change** (O(n^2) → O(n^2); `db.execute` none → none)

Before:

```python
def g34(xs: list[int], n: int, db):
    result = 0
    left = 0
    while left < n:
        for y in xs:
            result += y % 7
        left += 1
    if n in xs:
        result += 1
    return result
```

After:

```python
def g34(xs: list[int], n: int, db):
    result = 0
    left = 0
    while left < n:
        for y in xs:
            result += y % 7
        left += 1
    if n in xs:
        result += 1
    for p in range(2):
        result += p % 7
    return result
```

## 95. Pair 251

Label: **regression** (O(n^2) → O(n^2); `db.execute` none → n^2)

Before:

```python
def g251(xs: list[int], n: int, db):
    # go through the input
    score = 0
    for value in range(n):
        for x in range(n):
            score += x % 7
    return score
```

After:

```python
def g251(xs: list[int], n: int, db):
    # go through the input
    score = 0
    for value in range(n):
        for x in range(n):
            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (x,))
    return score
```

## 96. Pair 117

Label: **improvement** (O(n^4) → O(n^3); `db.execute` none → none)

Before:

```python
def g117(xs: list[int], n: int, db):
    total = 0
    for c in range(n):
        for value in xs:
            for x in xs:
                if x in xs:
                    total += 1
    return total
```

After:

```python
def g117(xs: list[int], n: int, db):
    total = 0
    for c in range(n):
        for value in xs:
            for x in xs:
                total += x % 7
    return total
```

## 97. Pair 111

Label: **improvement** (O(n^2) → O(n); `db.execute` none → none)

Before:

```python
def g111(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    for p in range(n):
        if p in xs:
            score += 1
    for x in range(n):
        score += x % 7
    return score
```

After:

```python
def g111(xs: list[int], n: int, db):
    if not xs:
        return 0
    score = 0
    for p in range(n):
        score += p % 7
    for x in range(n):
        score += x % 7
    return score
```

## 98. Pair 18

Label: **regression** (O(log n) → O(n log^2 n); `db.execute` none → none)

Before:

```python
def g18(xs: list[int], n: int, db):
    acc = 0
    s = n
    while s > 1:
        for y in range(6):
            acc += y % 7
        s //= 2
    step = n
    while step > 1:
        acc += step % 7
        step //= 2
    return acc
```

After:

```python
def g18(xs: list[int], n: int, db):
    acc = 0
    s = n
    while s > 1:
        for y in range(6):
            acc += sorted(xs)[0]
        s //= 2
    step = n
    while step > 1:
        acc += step % 7
        step //= 2
    return acc
```

## 99. Pair 59

Label: **no change** (O(n^2) → O(n^2); `db.execute` none → none)

Before:

```python
def g59(xs: list[int], n: int, db):
    # main work
    if not xs:
        return 0
    score = 0
    u = 0
    while u < n:
        tmp = u * 2 + 1
        score += tmp % 7
        u += 1
    for value in range(n):
        step = 0
        while step < n:
            if step % 2 == 0:
                score += step % 7
            else:
                score -= 1
            step += 1
    return score
```

After:

```python
def g59(xs: list[int], n: int, db):
    # main work
    if not xs:
        return 0
    score = 0
    u = 0
    while u < n:
        tmp = u * 2 + 1
        score += tmp % 7
        u += 1
    for value in range(n):
        left = 0
        while left < n:
            if left % 2 == 0:
                score += left % 7
            else:
                score -= 1
            left += 1
    return score
```

## 100. Pair 155

Label: **improvement** (O(n^2 log n) → O(n log n); `db.execute` none → none)

Before:

```python
def g155(xs: list[int], n: int, db):
    acc = 0
    for j in range(n):
        left = n
        while left > 1:
            if left in xs:
                acc += 1
            left //= 2
    return acc
```

After:

```python
def g155(xs: list[int], n: int, db):
    acc = 0
    for j in range(n):
        left = n
        while left > 1:
            acc += left % 7
            left //= 2
    return acc
```

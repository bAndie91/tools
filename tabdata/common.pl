#!/usr/bin/env perl

$0 =~ s/^.*\/([^\/]+)$/$1/;

# Note: review escape_tabdata subroutine before you think about changing $FS and $RS fundamental variables.
# Note: review "split $FS" calls if you ever change $FS to a single space char. "split ' '" is handled specially by Perl.
$FS = "\t";
$RS = $/ = "\n";
@Header = ();
%Header = ();

use Getopt::Long qw/:config no_ignore_case bundling pass_through require_order no_getopt_compat no_auto_abbrev/;
use List::Util qw/any/;
sub in_list { my $needle = shift; any {$_ eq $needle} @_ }
use Pod::Usage;
use Encode;
use open ':std', ':utf8';
use open ':utf8';

# take cli arguments as utf8 strings:
@ARGV = map {decode('UTF-8', $_, Encode::FB_CROAK)} @ARGV;
$OptionsTerminated = 0;
@OptionlikeOperands = ();
@OperandArgs = ();

if(%TabdataOptionDefs)
{
	GetOptions(
		'help|?' => sub{ pod2usage(-exitval=>0, -verbose=>99); },
		%TabdataOptionDefs,
	) or pod2usage(-exitval=>2, -verbose=>99);
	
	# when pass_through option is set:
	# Note that the options terminator (default "--"), if present, will also be passed through in @ARGV.
	if($ARGV[0] eq '--') { shift @ARGV; $OptionsTerminated = 1; }

	# an option-like first leftover followed by "--": Getopt::Long stopped at an unknown option
	if(not $OptionsTerminated and $ARGV[0] =~ /^-./ and in_list('--', @ARGV))
	{
		pod2usage(-exitval=>2, -verbose=>99, -msg=>"$0: unknown parameter: $ARGV[0]");
	}

	if(not $OptionsTerminated)
	{
		for my $arg (@ARGV)
		{
			if($arg =~ /^-./)
			{
				push @OptionlikeOperands, $arg;
			}
		}
	}
	@OperandArgs = @ARGV;
}


sub process_header
{
	$HeaderLine = $_[0];
	chomp $HeaderLine;
	@Header = map { unescape_tabdata($_) } split $FS, $HeaderLine;
	%Header = ();
	for my $idx (0..$#Header)
	{
		$Header{$Header[$idx]} = $idx;
	}
}

sub sys_read_line
{
	# read data from STDIN until $RS (usually newline) or EOF, whichever comes first.
	# and return with data.
	# $RS is consumed but not returned.
	# useful to avoid libc io-buffering in situations when the rest of STDIN will not be processed by the current process.
	
	my $line = '';
	my $c;
	binmode STDIN, ':bytes';
	$line .= $c while sysread(STDIN, $c, 1) and $c ne $RS;
	binmode STDIN, ':utf8';
	return $line;
}

sub read_record
{
	my $fd = shift;
	my $line = <$fd>;
	chomp $line;
	my @record = map { unescape_tabdata($_) } split $FS, $line;
	return @record;
}

sub output_record
{
	print join($FS, map { escape_tabdata($_) } @_).$RS;
}

sub escape_tabdata
{
	my $arbitrary_data = shift;
	# Note, may be wrong if $FS or $RS are changed.
	my $tabdata = $arbitrary_data =~ s/[\t\n\r\e\\]/'\\'.{"\t"=>'t', "\n"=>'n', "\r"=>'r', "\e"=>'e', "\\"=>'\\'}->{$&}/ger;
	return $tabdata;
}

sub unescape_tabdata
{
	my $tabdata = shift;
	my $raw = $tabdata =~ s/\\[tnre\\]/eval "\"$&\""/ger;
	return $raw;
}

sub kvpair_escape
{
	my $s = shift;
	if($s =~ /[""'' \\\t\r\n]/)
	{
		$s =~ s/\\/\\\\/g;
		$s =~ s/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/sprintf '\\x%02X', ord $&/eg;
		$s =~ s/[\t\n\r]/{"\t"=>'\t', "\n"=>'\n', "\r"=>'\r'}->{$&}/eg;
		$s =~ s/[""]/\\$&/g;
		$s = "\"$s\"";
	}
	return $s;
}

sub kvpair_unescape_replacement
{
	my $match = shift;
	my $whole_match = shift;
	
	if($match =~ /^x(..)$/)
	{
		# replace to the char represented with its hexadecimal char code
		return chr hex $1;
	}
	elsif($match =~ /^[trn]$/)
	{
		# replace \t, \r, and \n to TAB, CR, and LF respectively
		return eval "\"\\$match\"";
	}
	elsif($match =~ /^[""''\\]$/)
	{
		# replace escaped quotes and backslash itself to their unescaped form:
		return $match;
	}
	else
	{
		# leave backslash there for everything else:
		return $whole_match;
	}
}

sub kvpair_unescape
{
	my $s = shift;
	if($s =~ /^(?'quote'[""''])(?'value'.*)\g{quote}$/)
	{
		$s = $+{'value'} =~ s/\\(x([[:xdigit:]]{2})|.)/kvpair_unescape_replacement($1, $&)/egir;
	}
	return $s;
}

sub gen_fieldname_barewords_code
{
	my $fieldnames = shift;  # ARRAY ref
	my $code = '';
	for my $col (grep {/^[A-Z_][A-Z0-9_]*$/} @$fieldnames)
	{
		# define all (uppercase alpha-numeric only) column name as a subroutine
		# which return the given field's value.
		$code .= sprintf('sub %s { $F{"%s"} };', $col, $col);
	}
	return $code;
}

1;
